-- Everything the business has, including what an agent must never see.
-- Loaded by `rda init-db` with synthetic data. Owned by the admin role.

DROP SCHEMA IF EXISTS agent CASCADE;
DROP SCHEMA IF EXISTS raw CASCADE;
CREATE SCHEMA raw;

CREATE TABLE raw.customers (
    customer_id   integer PRIMARY KEY,
    name          text        NOT NULL,
    segment       text        NOT NULL,          -- contractor | retail | architect | industry
    city          text        NOT NULL,
    phone         text        NOT NULL,          -- contact data: never exposed to the agent
    email         text        NOT NULL,
    tax_id        text        NOT NULL,
    created_at    date        NOT NULL
);

CREATE TABLE raw.orders (
    order_id      integer PRIMARY KEY,
    customer_id   integer     NOT NULL REFERENCES raw.customers,
    confirmed_at  date        NOT NULL,
    status        text        NOT NULL,          -- confirmed | cancelled
    channel       text        NOT NULL,          -- google | meta | organic | walk_in
    amount_net    numeric(14,2) NOT NULL
);

CREATE TABLE raw.invoices (
    invoice_id    integer PRIMARY KEY,
    order_id      integer     NOT NULL REFERENCES raw.orders,
    issued_at     date        NOT NULL,
    kind          text        NOT NULL,          -- invoice | credit_note
    amount_net    numeric(14,2) NOT NULL         -- credit notes are negative
);

CREATE TABLE raw.payments (
    payment_id    integer PRIMARY KEY,
    invoice_id    integer     NOT NULL REFERENCES raw.invoices,
    paid_at       date        NOT NULL,
    amount        numeric(14,2) NOT NULL,
    bank_account  text        NOT NULL           -- treasury detail: not exposed
);

CREATE TABLE raw.ad_spend (
    day           date        NOT NULL,
    platform      text        NOT NULL,          -- google | meta
    campaign      text        NOT NULL,
    cost          numeric(12,2) NOT NULL,
    clicks        integer     NOT NULL,
    conversions   numeric(10,2) NOT NULL,        -- google: tracked conversions; meta: started conversations
    PRIMARY KEY (day, platform, campaign)
);

CREATE TABLE raw.chats (
    chat_id       integer PRIMARY KEY,
    customer_id   integer     REFERENCES raw.customers,
    started_at    date        NOT NULL,
    source        text        NOT NULL,          -- google | meta | organic
    first_message text        NOT NULL           -- free text, often with phone numbers: not exposed
);

CREATE TABLE raw.sync_status (
    source        text PRIMARY KEY,
    data_from     date NOT NULL,
    data_to       date NOT NULL
);
