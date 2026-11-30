-- db/migrate_link_method.sql
-- Adds user_input_line.link_method: how a BOQ line got its product (Insight 3 uses it
-- to measure how well the search ranks the product a person chose).
--   auto        matched by name when a file was uploaded (boq_pricing.match_product)
--   code        from a commodity code in the uploaded file
--   search      picked from the search box
--   suggestion  a similar product the user confirmed
--   manual      linked any other way
--   NULL        no product, or linked before this column existed
-- Run once on a database made from an older dump (the current dump already has it):
--   mysql --default-character-set=utf8mb4 < db/migrate_link_method.sql

USE boq_intelligence;

ALTER TABLE user_input_line
  ADD COLUMN link_method enum('auto','code','search','suggestion','manual') DEFAULT NULL
  AFTER product_id;
