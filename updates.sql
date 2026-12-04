CREATE OR REPLACE FUNCTION fn_create_dispatch(p_order_id INT, p_items JSONB, p_dispatch_date DATE DEFAULT CURRENT_DATE)
RETURNS INT
LANGUAGE plpgsql AS $$
DECLARE
  v_status VARCHAR; v_credit INT; v_id INT; v_item JSONB;
  v_year TEXT; v_ch INT; v_inv INT;
BEGIN
  SELECT so.order_status, c.credit_days INTO v_status, v_credit
  FROM sales_order so JOIN customer c ON c.customer_id = so.customer_id
  WHERE so.order_id = p_order_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Order % does not exist', p_order_id;
  END IF;
  IF v_status NOT IN ('Accepted','Partially Delivered') THEN
    RAISE EXCEPTION 'Order % is "%" and cannot be dispatched', p_order_id, v_status;
  END IF;
  IF p_items IS NULL OR jsonb_array_length(p_items) = 0 THEN
    RAISE EXCEPTION 'A dispatch must contain at least one batch';
  END IF;

  -- one dispatch at a time, so two users cannot get the same number
  PERFORM pg_advisory_xact_lock(341001);
  v_year := to_char(p_dispatch_date, 'YYYY');
  SELECT COALESCE(MAX(substring(challan_no FROM '[0-9]+$')::INT), 0) + 1 INTO v_ch
  FROM dispatch WHERE challan_no LIKE 'CH-' || v_year || '-%';
  SELECT COALESCE(MAX(substring(invoice_no FROM '[0-9]+$')::INT), 0) + 1 INTO v_inv
  FROM dispatch WHERE invoice_no LIKE 'INV-' || v_year || '-%';

  INSERT INTO dispatch (order_id, challan_no, invoice_no, dispatch_date, invoice_date, due_date)
  VALUES (p_order_id,
          'CH-'  || v_year || '-' || lpad(v_ch::TEXT, 4, '0'),
          'INV-' || v_year || '-' || lpad(v_inv::TEXT, 4, '0'),
          p_dispatch_date, p_dispatch_date, p_dispatch_date + v_credit)
  RETURNING dispatch_id INTO v_id;

  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items) LOOP
    INSERT INTO dispatch_item (dispatch_id, batch_id, quantity_dispatched)
    VALUES (v_id, (v_item->>'batch_id')::INT, (v_item->>'qty')::NUMERIC);
  END LOOP;
  RETURN v_id;
END $$;

DROP SEQUENCE IF EXISTS seq_challan;
DROP SEQUENCE IF EXISTS seq_invoice;

-- 2) Move a batch to another warehouse (storage rules are checked by trg_batch_storage)
CREATE OR REPLACE PROCEDURE sp_move_batch(p_batch_id INT, p_warehouse_id INT)
LANGUAGE plpgsql AS $$
DECLARE v_old INT;
BEGIN
  SELECT warehouse_id INTO v_old FROM batch WHERE batch_id = p_batch_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Batch % does not exist', p_batch_id;
  END IF;
  IF v_old = p_warehouse_id THEN
    RAISE EXCEPTION 'The batch is already in that warehouse';
  END IF;
  UPDATE batch SET warehouse_id = p_warehouse_id WHERE batch_id = p_batch_id;
END $$;

-- 3) BR18: note the outcome of a quality complaint in the order's remarks
CREATE OR REPLACE PROCEDURE sp_record_complaint_outcome(p_order_id INT, p_batch_id INT, p_outcome TEXT, p_note TEXT DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE v_batch VARCHAR;
BEGIN
  IF p_outcome NOT IN ('Replacement', 'Taken back', 'Pending') THEN
    RAISE EXCEPTION 'Outcome must be Replacement, Taken back or Pending';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM dispatch d JOIN dispatch_item di ON di.dispatch_id = d.dispatch_id
                 WHERE d.order_id = p_order_id AND di.batch_id = p_batch_id) THEN
    RAISE EXCEPTION 'Order % never received batch %', p_order_id, p_batch_id;
  END IF;
  SELECT batch_number INTO v_batch FROM batch WHERE batch_id = p_batch_id;
  UPDATE sales_order
  SET remarks = concat_ws(E'\n', remarks,
        to_char(CURRENT_DATE, 'YYYY-MM-DD') || ' Quality complaint, batch ' || v_batch || ': ' || p_outcome
        || COALESCE(' - ' || NULLIF(p_note, ''), ''))
  WHERE order_id = p_order_id;
END $$;

-- 4) Edit a payment (the total paid may not go above the invoice amount)
CREATE OR REPLACE PROCEDURE sp_update_payment(p_payment_id INT, p_amount NUMERIC, p_date DATE, p_remarks TEXT DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE v_dispatch INT; v_old NUMERIC; v_invoice NUMERIC; v_paid NUMERIC; v_room NUMERIC;
BEGIN
  SELECT dispatch_id, amount_received INTO v_dispatch, v_old FROM payment WHERE payment_id = p_payment_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Payment % does not exist', p_payment_id;
  END IF;
  SELECT invoice_amount, amount_paid INTO v_invoice, v_paid FROM v_invoice_summary WHERE dispatch_id = v_dispatch;
  v_room := v_invoice - (v_paid - v_old);
  IF p_amount > v_room THEN
    RAISE EXCEPTION 'Payment % exceeds outstanding balance %', p_amount, v_room;
  END IF;
  UPDATE payment SET amount_received = p_amount, payment_date = p_date, remarks = p_remarks
  WHERE payment_id = p_payment_id;
END $$;