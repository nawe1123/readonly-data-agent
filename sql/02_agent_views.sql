-- What the agent can read: one curated view per question family, no contact data,
-- no free text, no treasury. Views run with their owner's rights, so the agent
-- reads these rows without any grant on `raw`.

CREATE SCHEMA agent;

CREATE VIEW agent.customers AS
SELECT c.customer_id,
       c.name AS display_name,
       c.segment,
       c.city,
       c.created_at,
       (SELECT min(o.confirmed_at) FROM raw.orders o
         WHERE o.customer_id = c.customer_id AND o.status = 'confirmed') AS first_order_at
  FROM raw.customers c;
COMMENT ON VIEW agent.customers IS
  'One row per customer. No phone, email or tax id by design.';

CREATE VIEW agent.orders AS
SELECT order_id, customer_id, confirmed_at, status, channel, amount_net
  FROM raw.orders;
COMMENT ON VIEW agent.orders IS
  'Orders as confirmed by sales (status confirmed or cancelled). amount_net excludes tax. "Confirmed sales" = sum where status = confirmed.';

CREATE VIEW agent.invoices AS
SELECT i.invoice_id, i.order_id, o.customer_id, i.issued_at, i.kind, i.amount_net
  FROM raw.invoices i JOIN raw.orders o USING (order_id);
COMMENT ON VIEW agent.invoices IS
  'Invoices and credit notes (negative). "Invoiced net" = sum of amount_net over both kinds.';

CREATE VIEW agent.payments AS
SELECT p.payment_id, p.invoice_id, i.order_id, p.paid_at, p.amount
  FROM raw.payments p JOIN raw.invoices i USING (invoice_id);
COMMENT ON VIEW agent.payments IS
  'Money collected. No bank account detail.';

CREATE VIEW agent.ad_spend AS
SELECT day, platform, campaign, cost, clicks, conversions
  FROM raw.ad_spend;
COMMENT ON VIEW agent.ad_spend IS
  'Daily ad spend. conversions means tracked conversions on google and started conversations on meta: never add them up.';

CREATE VIEW agent.chats AS
SELECT chat_id, customer_id, started_at, source
  FROM raw.chats;
COMMENT ON VIEW agent.chats IS
  'Incoming chats, without the message text.';

CREATE VIEW agent.sync_status AS
SELECT source, data_from, data_to FROM raw.sync_status;
COMMENT ON VIEW agent.sync_status IS
  'First and last day loaded for each source.';
