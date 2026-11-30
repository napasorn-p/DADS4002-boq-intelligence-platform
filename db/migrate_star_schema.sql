-- db/migrate_star_schema.sql
-- One-time change of the price tables to a star schema (run once on a database made
-- from the old dump; db/boq_intelligence_dump.sql is already in the new layout).
--
-- Before: master_product held one row per PRICE (5 rows for a material sold by 5 stores)
--         and tpso_price / material_prices_long were 1:1 with it (same id).
-- After:  master_product is the DIMENSION, one row per PRODUCT:
--           RETAIL  one row per material (item_id), e.g. เสาเข็มไอ I-22 = 20000001
--           TPSO    one row per commodityNameTH
--         its id is the id of the product's first price row, so TPSO ids do not change.
--         tpso_price and material_prices_long are FACT tables (one row per price) and
--         point to their product with product_id: master_product 1 : N prices.
--         The per-price columns of the old master_product (store_name, price,
--         availability, price_basis, note, price_period, retrieved_date) were copies of
--         the fact tables, except the store price period, which moves to
--         material_prices_long.price_period. No price is added, removed or changed.
--         user_input_line.product_id is moved to the new product ids.
--
--   mysql --default-character-set=utf8mb4 < db/migrate_star_schema.sql

USE boq_intelligence;

CREATE TABLE master_product_new (
  id int NOT NULL,
  source enum('TPSO','RETAIL') NOT NULL,
  item_id int DEFAULT NULL,
  commodity_code char(16) DEFAULT NULL,
  category varchar(100) DEFAULT NULL,
  product_name varchar(500) NOT NULL,
  unit varchar(30) NOT NULL,
  quantity decimal(12,2) DEFAULT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_product (source, product_name),
  KEY idx_commodity (commodity_code),
  KEY idx_item (item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- one product per store material (the same in every store) ...
INSERT INTO master_product_new
SELECT MIN(id), 'RETAIL', item_id, MAX(commodity_code), MAX(category), MAX(product_name),
       MAX(unit), MAX(quantity)
FROM master_product WHERE source = 'RETAIL' GROUP BY item_id;

-- ... and one per TPSO product name
INSERT INTO master_product_new
SELECT MIN(id), 'TPSO', MAX(item_id), MAX(commodity_code), MAX(category), product_name,
       MAX(unit), MAX(quantity)
FROM master_product WHERE source = 'TPSO' GROUP BY product_name;

-- fact tables point to their product
ALTER TABLE material_prices_long
  DROP FOREIGN KEY fk_retail_master,
  ADD COLUMN product_id int DEFAULT NULL AFTER id,
  ADD COLUMN price_period char(7) DEFAULT NULL AFTER note;
UPDATE material_prices_long r
  JOIN master_product_new p ON p.source = 'RETAIL' AND p.item_id = r.item_id
  JOIN master_product m ON m.id = r.id
SET r.product_id = p.id, r.price_period = m.price_period;

ALTER TABLE tpso_price
  DROP FOREIGN KEY fk_tpso_master,
  ADD COLUMN product_id int DEFAULT NULL AFTER id;
UPDATE tpso_price t
  JOIN master_product_new p ON p.source = 'TPSO' AND p.product_name = t.commodityNameTH
SET t.product_id = p.id;

-- BOQ lines linked to a price row now link to that row's product
ALTER TABLE user_input_line DROP FOREIGN KEY fk_line_product;
UPDATE user_input_line l JOIN material_prices_long r ON r.id = l.product_id
SET l.product_id = r.product_id;
UPDATE user_input_line l JOIN tpso_price t ON t.id = l.product_id
SET l.product_id = t.product_id;

DROP TABLE master_product;
RENAME TABLE master_product_new TO master_product;

ALTER TABLE material_prices_long
  MODIFY product_id int NOT NULL,
  MODIFY price_period char(7) NOT NULL,
  ADD KEY idx_product (product_id),
  ADD CONSTRAINT fk_retail_product FOREIGN KEY (product_id) REFERENCES master_product (id);
ALTER TABLE tpso_price
  MODIFY product_id int NOT NULL,
  ADD UNIQUE KEY uq_product_period (product_id, type, curYear, curMonth),
  ADD CONSTRAINT fk_tpso_product FOREIGN KEY (product_id) REFERENCES master_product (id);
ALTER TABLE user_input_line
  ADD CONSTRAINT fk_line_product FOREIGN KEY (product_id) REFERENCES master_product (id);
