CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE supplier (
  supplier_id    SERIAL PRIMARY KEY,
  supplier_name  VARCHAR(150) NOT NULL,
  supplier_type  VARCHAR(10)  NOT NULL CHECK (supplier_type IN ('Local','Foreign')),
  contact_person VARCHAR(100),
  phone          VARCHAR(30),
  email          VARCHAR(100),
  country        VARCHAR(60),
  address        TEXT
);

CREATE TABLE warehouse (
  warehouse_id       SERIAL PRIMARY KEY,
  warehouse_name     VARCHAR(100) NOT NULL UNIQUE,
  address            TEXT,
  has_cold_storage   BOOLEAN NOT NULL DEFAULT FALSE,
  handles_controlled BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE material (
  material_id     SERIAL PRIMARY KEY,
  material_name   VARCHAR(150) NOT NULL UNIQUE,
  category        VARCHAR(80),
  unit_of_measure VARCHAR(20)  NOT NULL,
  storage_type    VARCHAR(10)  NOT NULL DEFAULT 'Ambient' CHECK (storage_type IN ('Ambient','Cold')),
  is_controlled   BOOLEAN NOT NULL DEFAULT FALSE,
  reorder_level   NUMERIC(12,2) CHECK (reorder_level >= 0)
);

CREATE TABLE customer (
  customer_id     SERIAL PRIMARY KEY,
  company_name    VARCHAR(150) NOT NULL,
  drug_license_no VARCHAR(60)  NOT NULL UNIQUE,
  contact_person  VARCHAR(100),
  phone           VARCHAR(30),
  email           VARCHAR(100),
  address         TEXT,
  credit_days     INT NOT NULL DEFAULT 30 CHECK (credit_days >= 0),
  account_status  VARCHAR(10) NOT NULL DEFAULT 'Active' CHECK (account_status IN ('Active','Blocked')),
  customer_type   VARCHAR(12) NOT NULL CHECK (customer_type IN ('Repeat','Occasional'))
);

CREATE TABLE batch (
  batch_id              SERIAL PRIMARY KEY,
  material_id           INT NOT NULL REFERENCES material (material_id),
  supplier_id           INT NOT NULL REFERENCES supplier (supplier_id),
  warehouse_id          INT NOT NULL REFERENCES warehouse (warehouse_id),
  batch_number          VARCHAR(60)  NOT NULL,
  manufacturer_name     VARCHAR(150) NOT NULL,
  manufacturing_date    DATE NOT NULL,
  expiry_date           DATE NOT NULL,
  received_date         DATE NOT NULL DEFAULT CURRENT_DATE,
  quantity_received     NUMERIC(12,2) NOT NULL CHECK (quantity_received > 0),
  landing_cost_per_unit NUMERIC(12,2) CHECK (landing_cost_per_unit >= 0),
  coa_reference         VARCHAR(100),
  quality_status        VARCHAR(12) NOT NULL DEFAULT 'Approved' CHECK (quality_status IN ('Approved','Quarantined')),
  CONSTRAINT uq_batch UNIQUE (material_id, manufacturer_name, batch_number),
  CONSTRAINT ck_batch_dates CHECK (expiry_date > manufacturing_date)
);

CREATE TABLE sales_order (
  order_id        SERIAL PRIMARY KEY,
  customer_id     INT NOT NULL REFERENCES customer (customer_id),
  inquiry_date    DATE NOT NULL DEFAULT CURRENT_DATE,
  inquiry_channel VARCHAR(10) NOT NULL CHECK (inquiry_channel IN ('Call','Email')),
  quotation_date  DATE,
  accepted_date   DATE,
  order_status    VARCHAR(30) NOT NULL DEFAULT 'Inquiry'
                  CHECK (order_status IN ('Inquiry','Quoted','Accepted','Partially Delivered','Delivered','Cancelled')),
  remarks         TEXT,
  CONSTRAINT ck_order_dates CHECK (
    (quotation_date IS NULL OR quotation_date >= inquiry_date) AND
    (accepted_date  IS NULL OR (quotation_date IS NOT NULL AND accepted_date >= quotation_date))
  )
);

CREATE TABLE order_item (
  order_id            INT NOT NULL REFERENCES sales_order (order_id) ON DELETE CASCADE,
  material_id         INT NOT NULL REFERENCES material (material_id),
  quantity_requested  NUMERIC(12,2) NOT NULL CHECK (quantity_requested > 0),
  quoted_unit_price   NUMERIC(12,2) NOT NULL CHECK (quoted_unit_price >= 0),
  min_expiry_required DATE,
  PRIMARY KEY (order_id, material_id)
);

CREATE TABLE dispatch (
  dispatch_id   SERIAL PRIMARY KEY,
  order_id      INT NOT NULL REFERENCES sales_order (order_id),
  challan_no    VARCHAR(40) NOT NULL UNIQUE,
  invoice_no    VARCHAR(40) NOT NULL UNIQUE,
  dispatch_date DATE NOT NULL,
  invoice_date  DATE NOT NULL,
  due_date      DATE NOT NULL,
  CONSTRAINT ck_due_date CHECK (due_date >= invoice_date)
);

CREATE TABLE dispatch_item (
  dispatch_id         INT NOT NULL REFERENCES dispatch (dispatch_id) ON DELETE CASCADE,
  batch_id            INT NOT NULL REFERENCES batch (batch_id),
  quantity_dispatched NUMERIC(12,2) NOT NULL CHECK (quantity_dispatched > 0),
  PRIMARY KEY (dispatch_id, batch_id)
);

CREATE TABLE payment (
  payment_id      SERIAL PRIMARY KEY,
  dispatch_id     INT NOT NULL REFERENCES dispatch (dispatch_id),
  payment_date    DATE NOT NULL DEFAULT CURRENT_DATE,
  amount_received NUMERIC(12,2) NOT NULL CHECK (amount_received > 0),
  remarks         TEXT
);

-- Supporting tables (not ER entities)
CREATE TABLE app_user (
  user_id       SERIAL PRIMARY KEY,
  username      VARCHAR(50) NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name     VARCHAR(100),
  role          VARCHAR(20) NOT NULL CHECK (role IN ('Admin','Sales','Warehouse','Accounts'))
);

CREATE TABLE app_setting (
  setting_key   VARCHAR(50) PRIMARY KEY,
  setting_value VARCHAR(100) NOT NULL
);
INSERT INTO app_setting VALUES ('near_expiry_days', '90');

CREATE SEQUENCE seq_challan START 1;
CREATE SEQUENCE seq_invoice START 1;

CREATE INDEX idx_batch_material   ON batch (material_id);
CREATE INDEX idx_dispatch_order   ON dispatch (order_id);
CREATE INDEX idx_ditem_batch      ON dispatch_item (batch_id);
CREATE INDEX idx_payment_dispatch ON payment (dispatch_id);



/*--views.sql--*/
CREATE VIEW v_batch_stock AS
SELECT b.batch_id, b.material_id, m.material_name, b.batch_number, b.manufacturer_name,
       b.warehouse_id, w.warehouse_name, b.received_date, b.expiry_date, b.quality_status,
       b.quantity_received,
       b.quantity_received - COALESCE(SUM(di.quantity_dispatched), 0) AS quantity_available
FROM batch b
JOIN material  m ON m.material_id  = b.material_id
JOIN warehouse w ON w.warehouse_id = b.warehouse_id
LEFT JOIN dispatch_item di ON di.batch_id = b.batch_id
GROUP BY b.batch_id, m.material_id, w.warehouse_id;

CREATE VIEW v_near_expiry AS
SELECT v.*, (v.expiry_date - CURRENT_DATE) AS days_left
FROM v_batch_stock v
WHERE v.quantity_available > 0
  AND v.expiry_date >= CURRENT_DATE
  AND (v.expiry_date - CURRENT_DATE) <=
      (SELECT setting_value::INT FROM app_setting WHERE setting_key = 'near_expiry_days')
ORDER BY v.expiry_date;

CREATE VIEW v_material_stock AS
SELECT m.material_id, m.material_name, m.unit_of_measure, m.reorder_level,
       COALESCE(SUM(v.quantity_available)
         FILTER (WHERE v.quality_status = 'Approved' AND v.expiry_date >= CURRENT_DATE), 0) AS total_available,
       COALESCE(SUM(v.quantity_available)
         FILTER (WHERE v.quality_status = 'Approved' AND v.expiry_date >= CURRENT_DATE), 0)
         <= COALESCE(m.reorder_level, 0) AS needs_reorder
FROM material m
LEFT JOIN v_batch_stock v ON v.material_id = m.material_id
GROUP BY m.material_id;

CREATE VIEW v_invoice_summary AS
SELECT d.dispatch_id, d.order_id, so.customer_id, c.company_name,
       d.challan_no, d.invoice_no, d.invoice_date, d.due_date,
       COALESCE(l.invoice_amount, 0) AS invoice_amount,
       COALESCE(p.paid, 0)           AS amount_paid,
       COALESCE(l.invoice_amount, 0) - COALESCE(p.paid, 0) AS balance,
       CASE
         WHEN COALESCE(p.paid, 0) = 0 THEN 'Unpaid'
         WHEN COALESCE(p.paid, 0) >= COALESCE(l.invoice_amount, 0) THEN 'Paid'
         ELSE 'Partial'
       END AS payment_status
FROM dispatch d
JOIN sales_order so ON so.order_id = d.order_id
JOIN customer c     ON c.customer_id = so.customer_id
LEFT JOIN (
  SELECT d2.dispatch_id, SUM(di.quantity_dispatched * oi.quoted_unit_price) AS invoice_amount
  FROM dispatch d2
  JOIN dispatch_item di ON di.dispatch_id = d2.dispatch_id
  JOIN batch b          ON b.batch_id = di.batch_id
  JOIN order_item oi    ON oi.order_id = d2.order_id AND oi.material_id = b.material_id
  GROUP BY d2.dispatch_id
) l ON l.dispatch_id = d.dispatch_id
LEFT JOIN (
  SELECT dispatch_id, SUM(amount_received) AS paid FROM payment GROUP BY dispatch_id
) p ON p.dispatch_id = d.dispatch_id;

CREATE VIEW v_overdue AS
SELECT s.*, (CURRENT_DATE - s.due_date) AS days_overdue
FROM v_invoice_summary s
WHERE s.balance > 0 AND s.due_date < CURRENT_DATE
ORDER BY s.due_date;

CREATE VIEW v_top_suppliers AS
SELECT s.supplier_id, s.supplier_name,
       COUNT(b.batch_id) AS batches_supplied,
       COALESCE(SUM(b.quantity_received), 0) AS total_quantity,
       COALESCE(SUM(b.quantity_received * b.landing_cost_per_unit), 0) AS total_value
FROM supplier s
LEFT JOIN batch b ON b.supplier_id = s.supplier_id
GROUP BY s.supplier_id
ORDER BY total_value DESC;

/*--routines.sql--*/
CREATE FUNCTION fn_receive_batch(
  p_material_id INT, p_supplier_id INT, p_warehouse_id INT,
  p_batch_number VARCHAR, p_manufacturer VARCHAR,
  p_mfg DATE, p_expiry DATE, p_qty NUMERIC, p_cost NUMERIC,
  p_coa VARCHAR DEFAULT NULL, p_received DATE DEFAULT CURRENT_DATE
) RETURNS INT
LANGUAGE plpgsql AS $$
DECLARE v_id INT;
BEGIN
  INSERT INTO batch (material_id, supplier_id, warehouse_id, batch_number, manufacturer_name,
                     manufacturing_date, expiry_date, received_date, quantity_received,
                     landing_cost_per_unit, coa_reference)
  VALUES (p_material_id, p_supplier_id, p_warehouse_id, p_batch_number, p_manufacturer,
          p_mfg, p_expiry, p_received, p_qty, p_cost, p_coa)
  RETURNING batch_id INTO v_id;
  RETURN v_id;
END $$;

CREATE FUNCTION fn_suggest_fifo(p_material_id INT, p_qty NUMERIC, p_min_expiry DATE DEFAULT NULL)
RETURNS TABLE (batch_id INT, batch_number VARCHAR, received_date DATE, expiry_date DATE,
               available NUMERIC, suggested_qty NUMERIC)
LANGUAGE plpgsql AS $$
BEGIN
  RETURN QUERY
  SELECT t.batch_id, t.batch_number, t.received_date, t.expiry_date, t.quantity_available,
         LEAST(t.quantity_available, p_qty - t.running_before)
  FROM (
    SELECT v.batch_id, v.batch_number, v.received_date, v.expiry_date, v.quantity_available,
           COALESCE(SUM(v.quantity_available) OVER (
             ORDER BY v.received_date, v.batch_id
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS running_before
    FROM v_batch_stock v
    WHERE v.material_id = p_material_id
      AND v.quality_status = 'Approved'
      AND v.expiry_date >= CURRENT_DATE
      AND v.quantity_available > 0
      AND (p_min_expiry IS NULL OR v.expiry_date >= p_min_expiry)
  ) t
  WHERE t.running_before < p_qty
  ORDER BY t.received_date, t.batch_id;
END $$;

-- p_items example: '[{"batch_id":1,"qty":100},{"batch_id":3,"qty":50}]'
CREATE FUNCTION fn_create_dispatch(p_order_id INT, p_items JSONB, p_dispatch_date DATE DEFAULT CURRENT_DATE)
RETURNS INT
LANGUAGE plpgsql AS $$
DECLARE
  v_status VARCHAR; v_credit INT; v_id INT; v_item JSONB;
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

  INSERT INTO dispatch (order_id, challan_no, invoice_no, dispatch_date, invoice_date, due_date)
  VALUES (p_order_id,
          'CH-'  || to_char(p_dispatch_date,'YYYY') || '-' || lpad(nextval('seq_challan')::TEXT, 4, '0'),
          'INV-' || to_char(p_dispatch_date,'YYYY') || '-' || lpad(nextval('seq_invoice')::TEXT, 4, '0'),
          p_dispatch_date, p_dispatch_date, p_dispatch_date + v_credit)
  RETURNING dispatch_id INTO v_id;

  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items) LOOP
    INSERT INTO dispatch_item (dispatch_id, batch_id, quantity_dispatched)
    VALUES (v_id, (v_item->>'batch_id')::INT, (v_item->>'qty')::NUMERIC);
  END LOOP;
  RETURN v_id;
END $$;

CREATE PROCEDURE sp_record_payment(p_dispatch_id INT, p_amount NUMERIC,
                                   p_date DATE DEFAULT CURRENT_DATE, p_remarks TEXT DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE v_balance NUMERIC;
BEGIN
  SELECT balance INTO v_balance FROM v_invoice_summary WHERE dispatch_id = p_dispatch_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Dispatch % does not exist', p_dispatch_id;
  END IF;
  IF p_amount > v_balance THEN
    RAISE EXCEPTION 'Payment % exceeds outstanding balance %', p_amount, v_balance;
  END IF;
  INSERT INTO payment (dispatch_id, payment_date, amount_received, remarks)
  VALUES (p_dispatch_id, p_date, p_amount, p_remarks);
END $$;

CREATE PROCEDURE sp_quarantine_batch(p_batch_id INT)
LANGUAGE plpgsql AS $$
BEGIN
  UPDATE batch SET quality_status = 'Quarantined' WHERE batch_id = p_batch_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Batch % does not exist', p_batch_id;
  END IF;
END $$;

CREATE FUNCTION fn_batch_customers(p_batch_id INT)
RETURNS TABLE (customer_id INT, company_name VARCHAR, order_id INT, dispatch_id INT,
               challan_no VARCHAR, dispatch_date DATE, quantity_dispatched NUMERIC)
LANGUAGE sql AS $$
  SELECT c.customer_id, c.company_name, d.order_id, d.dispatch_id, d.challan_no,
         d.dispatch_date, di.quantity_dispatched
  FROM dispatch_item di
  JOIN dispatch d     ON d.dispatch_id = di.dispatch_id
  JOIN sales_order so ON so.order_id = d.order_id
  JOIN customer c     ON c.customer_id = so.customer_id
  WHERE di.batch_id = p_batch_id
  ORDER BY d.dispatch_date;
$$;


/*--triggers.sql--*/
-- BR5: blocked customers get no new inquiries or quotations
CREATE FUNCTION trg_fn_blocked_customer() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE v_status VARCHAR;
BEGIN
  IF TG_OP = 'INSERT' OR (NEW.order_status IS DISTINCT FROM OLD.order_status
                          AND NEW.order_status IN ('Quoted','Accepted')) THEN
    SELECT account_status INTO v_status FROM customer WHERE customer_id = NEW.customer_id;
    IF v_status = 'Blocked' THEN
      RAISE EXCEPTION 'Customer % is Blocked: no new quotations or orders allowed', NEW.customer_id;
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_blocked_customer
BEFORE INSERT OR UPDATE OF order_status ON sales_order
FOR EACH ROW EXECUTE FUNCTION trg_fn_blocked_customer();

-- BR13: cold-storage and controlled-substance placement
CREATE FUNCTION trg_fn_batch_storage() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE v_storage VARCHAR; v_controlled BOOLEAN; v_cold BOOLEAN; v_handles BOOLEAN;
BEGIN
  SELECT storage_type, is_controlled INTO v_storage, v_controlled
  FROM material WHERE material_id = NEW.material_id;
  SELECT has_cold_storage, handles_controlled INTO v_cold, v_handles
  FROM warehouse WHERE warehouse_id = NEW.warehouse_id;
  IF v_storage = 'Cold' AND NOT v_cold THEN
    RAISE EXCEPTION 'Material needs cold storage but warehouse % has none', NEW.warehouse_id;
  END IF;
  IF v_controlled AND NOT v_handles THEN
    RAISE EXCEPTION 'Material is controlled but warehouse % cannot handle controlled substances', NEW.warehouse_id;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_batch_storage
BEFORE INSERT OR UPDATE OF material_id, warehouse_id ON batch
FOR EACH ROW EXECUTE FUNCTION trg_fn_batch_storage();

-- BR15: validate every dispatched batch line
CREATE FUNCTION trg_fn_dispatch_item_check() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
  v_mat INT; v_expiry DATE; v_quality VARCHAR; v_avail NUMERIC;
  v_order INT; v_requested NUMERIC; v_already NUMERIC;
BEGIN
  SELECT material_id, expiry_date, quality_status INTO v_mat, v_expiry, v_quality
  FROM batch WHERE batch_id = NEW.batch_id;
  IF v_expiry < CURRENT_DATE THEN
    RAISE EXCEPTION 'Batch % is expired and cannot be dispatched', NEW.batch_id;
  END IF;
  IF v_quality <> 'Approved' THEN
    RAISE EXCEPTION 'Batch % is % and cannot be dispatched', NEW.batch_id, v_quality;
  END IF;

  SELECT quantity_available INTO v_avail FROM v_batch_stock WHERE batch_id = NEW.batch_id;
  IF NEW.quantity_dispatched > v_avail THEN
    RAISE EXCEPTION 'Batch %: requested % but only % available', NEW.batch_id, NEW.quantity_dispatched, v_avail;
  END IF;

  SELECT order_id INTO v_order FROM dispatch WHERE dispatch_id = NEW.dispatch_id;
  SELECT quantity_requested INTO v_requested FROM order_item
  WHERE order_id = v_order AND material_id = v_mat;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Batch % is of a material that is not on order %', NEW.batch_id, v_order;
  END IF;
  SELECT COALESCE(SUM(di.quantity_dispatched), 0) INTO v_already
  FROM dispatch_item di
  JOIN dispatch d ON d.dispatch_id = di.dispatch_id
  JOIN batch b    ON b.batch_id = di.batch_id
  WHERE d.order_id = v_order AND b.material_id = v_mat;
  IF v_already + NEW.quantity_dispatched > v_requested THEN
    RAISE EXCEPTION 'Dispatch exceeds ordered quantity (ordered %, already sent %, now %)',
                    v_requested, v_already, NEW.quantity_dispatched;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_dispatch_item_check
BEFORE INSERT ON dispatch_item
FOR EACH ROW EXECUTE FUNCTION trg_fn_dispatch_item_check();

-- BR9: keep order status in step with dispatched quantities
CREATE FUNCTION trg_fn_order_status() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE v_order INT; v_done BOOLEAN;
BEGIN
  SELECT order_id INTO v_order FROM dispatch WHERE dispatch_id = NEW.dispatch_id;
  SELECT NOT EXISTS (
    SELECT 1 FROM order_item oi
    WHERE oi.order_id = v_order
      AND oi.quantity_requested > COALESCE((
        SELECT SUM(di.quantity_dispatched)
        FROM dispatch_item di
        JOIN dispatch d ON d.dispatch_id = di.dispatch_id
        JOIN batch b    ON b.batch_id = di.batch_id
        WHERE d.order_id = oi.order_id AND b.material_id = oi.material_id), 0)
  ) INTO v_done;
  UPDATE sales_order
  SET order_status = CASE WHEN v_done THEN 'Delivered' ELSE 'Partially Delivered' END
  WHERE order_id = v_order;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_order_status
AFTER INSERT ON dispatch_item
FOR EACH ROW EXECUTE FUNCTION trg_fn_order_status();

/*--seed.sql--*/
INSERT INTO warehouse (warehouse_name, address, has_cold_storage, handles_controlled) VALUES
 ('Korangi Main Store',      'Korangi Industrial Area, Karachi', FALSE, FALSE),
 ('SITE Cold Store',         'SITE Area, Karachi',               TRUE,  FALSE),
 ('Port Qasim Secure Store', 'Port Qasim, Karachi',              TRUE,  TRUE);

INSERT INTO supplier (supplier_name, supplier_type, contact_person, phone, email, country, address) VALUES
 ('Karachi Chem Traders',       'Local',   'Imran Ali',  '021-3555-0101',  'imran@kct.example.com',  'Pakistan', 'Karachi'),
 ('Lahore Excipients Co',       'Local',   'Faisal Mir', '042-3555-0102',  'faisal@lec.example.com', 'Pakistan', 'Lahore'),
 ('Shanghai ChemSource',        'Foreign', 'Li Wei',     '+86-21-5550-103','liwei@scs.example.com',  'China',    'Shanghai'),
 ('Gujarat Pharma Ingredients', 'Foreign', 'R. Patel',   '+91-79-5550-104','patel@gpi.example.com',  'India',    'Ahmedabad');

INSERT INTO material (material_name, category, unit_of_measure, storage_type, is_controlled, reorder_level) VALUES
 ('Microcrystalline Cellulose', 'Binder',        'kg', 'Ambient', FALSE, 500),
 ('Lactose Monohydrate',        'Filler',        'kg', 'Ambient', FALSE, 400),
 ('Magnesium Stearate',         'Lubricant',     'kg', 'Ambient', FALSE, 100),
 ('Povidone K30',               'Binder',        'kg', 'Ambient', FALSE, 150),
 ('Sodium Benzoate',            'Preservative',  'kg', 'Ambient', FALSE, 100),
 ('HPMC',                       'Coating agent', 'kg', 'Ambient', FALSE, 200),
 ('Orange Flavour Concentrate', 'Flavour',       'L',  'Cold',    FALSE, 50),
 ('Ethanol Absolute',           'Solvent',       'L',  'Ambient', TRUE,  200);

INSERT INTO customer (company_name, drug_license_no, contact_person, phone, email, address, credit_days, account_status, customer_type) VALUES
 ('Alpha Pharma (Pvt) Ltd',    'DL-KHI-0001', 'Sana Raza',   '021-3555-0201', 'sana@alpha.example.com',      'Karachi',   45, 'Active',  'Repeat'),
 ('Bright Health Labs',        'DL-KHI-0002', 'Omar Sheikh', '021-3555-0202', 'omar@bright.example.com',     'Karachi',   30, 'Active',  'Repeat'),
 ('Crescent Therapeutics',     'DL-LHE-0003', 'Hina Malik',  '042-3555-0203', 'hina@crescent.example.com',   'Lahore',    60, 'Active',  'Occasional'),
 ('Delta Remedies',            'DL-KHI-0004', 'Bilal Khan',  '021-3555-0204', 'bilal@delta.example.com',     'Karachi',   30, 'Blocked', 'Occasional'),
 ('Evergreen Pharmaceuticals', 'DL-ISB-0005', 'Zara Noor',   '051-3555-0205', 'zara@evergreen.example.com',  'Islamabad', 45, 'Active',  'Repeat');

INSERT INTO batch (material_id, supplier_id, warehouse_id, batch_number, manufacturer_name,
                   manufacturing_date, expiry_date, received_date, quantity_received,
                   landing_cost_per_unit, coa_reference, quality_status) VALUES
 (1,3,1,'MCC-24A01','Shandong Excip Ltd',  CURRENT_DATE-400, CURRENT_DATE+330, CURRENT_DATE-120, 1000, 450,  'COA-MCC-24A01','Approved'),
 (1,1,1,'MCC-25B07','Shandong Excip Ltd',  CURRENT_DATE-150, CURRENT_DATE+580, CURRENT_DATE-30,   800, 470,  'COA-MCC-25B07','Approved'),
 (2,4,1,'LAC-24C11','Gujarat Dairy Chem',  CURRENT_DATE-500, CURRENT_DATE+60,  CURRENT_DATE-200,  600, 300,  'COA-LAC-24C11','Approved'),
 (2,4,1,'LAC-25D02','Gujarat Dairy Chem',  CURRENT_DATE-100, CURRENT_DATE+620, CURRENT_DATE-20,   700, 310,  'COA-LAC-25D02','Approved'),
 (3,2,1,'MGS-24E05','Punjab Stearates',    CURRENT_DATE-600, CURRENT_DATE-10,  CURRENT_DATE-300,  100, 900,  'COA-MGS-24E05','Approved'),
 (3,2,1,'MGS-25F03','Punjab Stearates',    CURRENT_DATE-200, CURRENT_DATE+640, CURRENT_DATE-110,  150, 920,  'COA-MGS-25F03','Approved'),
 (4,3,1,'PVP-25G09','Hubei Polymer Co',    CURRENT_DATE-250, CURRENT_DATE+500, CURRENT_DATE-120,  300, 1200, 'COA-PVP-25G09','Approved'),
 (5,1,1,'SBZ-25H01','Indus Preservatives', CURRENT_DATE-120, CURRENT_DATE+450, CURRENT_DATE-40,   250, 380,  'COA-SBZ-25H01','Approved'),
 (6,3,1,'HPM-25J04','Anhui Cellulose',     CURRENT_DATE-180, CURRENT_DATE+700, CURRENT_DATE-45,   400, 2100, 'COA-HPM-25J04','Approved'),
 (7,4,2,'FLV-25K02','Mumbai Flavours',     CURRENT_DATE-60,  CURRENT_DATE+45,  CURRENT_DATE-25,    60, 5200, 'COA-FLV-25K02','Approved'),
 (8,1,3,'ETH-25L06','Sind Distilleries',   CURRENT_DATE-70,  CURRENT_DATE+400, CURRENT_DATE-35,   300, 650,  'COA-ETH-25L06','Approved'),
 (1,3,1,'MCC-25M10','Shandong Excip Ltd',  CURRENT_DATE-20,  CURRENT_DATE+700, CURRENT_DATE-5,    500, 480,  'COA-MCC-25M10','Quarantined');

INSERT INTO sales_order (customer_id, inquiry_date, inquiry_channel, quotation_date, accepted_date, order_status) VALUES
 (1, CURRENT_DATE-40, 'Call',  CURRENT_DATE-38, CURRENT_DATE-36, 'Accepted'),
 (2, CURRENT_DATE-80, 'Email', CURRENT_DATE-79, CURRENT_DATE-77, 'Accepted'),
 (3, CURRENT_DATE-10, 'Call',  CURRENT_DATE-9,  NULL,            'Quoted'),
 (5, CURRENT_DATE-3,  'Email', NULL,            NULL,            'Inquiry'),
 (1, CURRENT_DATE-15, 'Email', CURRENT_DATE-14, CURRENT_DATE-13, 'Accepted');

INSERT INTO order_item (order_id, material_id, quantity_requested, quoted_unit_price) VALUES
 (1,1,600,520), (1,2,300,350),
 (2,3, 80,1000),(2,4,100,1300),
 (3,6,100,2300),
 (4,7, 20,5600),
 (5,1,400,510), (5,5,100,420), (5,8, 50,700);

SELECT fn_create_dispatch(2, '[{"batch_id":6,"qty":80},{"batch_id":7,"qty":100}]', CURRENT_DATE-75);
SELECT fn_create_dispatch(1, '[{"batch_id":1,"qty":600},{"batch_id":3,"qty":200}]', CURRENT_DATE-30);
SELECT fn_create_dispatch(1, '[{"batch_id":3,"qty":100}]',                           CURRENT_DATE-20);
SELECT fn_create_dispatch(5, '[{"batch_id":1,"qty":400},{"batch_id":11,"qty":50}]', CURRENT_DATE-10);

CALL sp_record_payment(1, 100000, CURRENT_DATE-50, 'Part payment');
CALL sp_record_payment(2, 200000, CURRENT_DATE-15, 'Cheque');
CALL sp_record_payment(3,  35000, CURRENT_DATE-5,  'Bank transfer');

-- Test logins, password for all four: Pass@123
INSERT INTO app_user (username, password_hash, full_name, role) VALUES
 ('admin',     crypt('Pass@123', gen_salt('bf')), 'Owner / Admin',       'Admin'),
 ('sales',     crypt('Pass@123', gen_salt('bf')), 'Sales Executive',     'Sales'),
 ('warehouse', crypt('Pass@123', gen_salt('bf')), 'Warehouse Executive', 'Warehouse'),
 ('accounts',  crypt('Pass@123', gen_salt('bf')), 'Accounts Executive',  'Accounts');



 SELECT * FROM v_batch_stock;

 