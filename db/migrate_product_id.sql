-- db/migrate_product_id.sql
-- Second step after db/migrate_star_schema.sql (run once on a database made from the
-- star-schema dump of 2026-11-30; db/boq_intelligence_dump.sql is already in this layout).
--
--   * master_product.id is renamed product_id: one key for the products of both sources
--   * the fact tables lose their own id; a price is identified by its product:
--       material_prices_long  PRIMARY KEY (product_id, store_name)
--       tpso_price            PRIMARY KEY (product_id, type, curYear, curMonth)
-- No price is added, removed or changed.
--
--   mysql --default-character-set=utf8mb4 < db/migrate_product_id.sql

USE boq_intelligence;

ALTER TABLE user_input_line DROP FOREIGN KEY fk_line_product;
ALTER TABLE material_prices_long DROP FOREIGN KEY fk_retail_product;
ALTER TABLE tpso_price DROP FOREIGN KEY fk_tpso_product;

ALTER TABLE master_product RENAME COLUMN id TO product_id;

ALTER TABLE material_prices_long
  DROP PRIMARY KEY,
  DROP COLUMN id,
  DROP KEY idx_product,
  ADD PRIMARY KEY (product_id, store_name),
  ADD CONSTRAINT fk_retail_product FOREIGN KEY (product_id) REFERENCES master_product (product_id);

ALTER TABLE tpso_price
  DROP PRIMARY KEY,
  DROP COLUMN id,
  DROP KEY uq_product_period,
  ADD PRIMARY KEY (product_id, type, curYear, curMonth),
  ADD CONSTRAINT fk_tpso_product FOREIGN KEY (product_id) REFERENCES master_product (product_id);

ALTER TABLE user_input_line
  ADD CONSTRAINT fk_line_product FOREIGN KEY (product_id) REFERENCES master_product (product_id);
