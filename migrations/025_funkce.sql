-- Zastupitelé: function in a term from config/usneseni/funkce.yaml (starosta, mistostarosta,
-- rada = další člen rady), NULL for a member without one.
ALTER TABLE memberships ADD COLUMN IF NOT EXISTS role text;
