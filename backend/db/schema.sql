-- AI Deal Hunter: baza produktów, ofert, obserwacji cen i ocen okazji (PostgreSQL 16+)
-- Kwoty w groszach (BIGINT), żeby uniknąć błędów zaokrągleń. Waluta startowa: PLN.

CREATE TABLE sources (
    id              BIGSERIAL PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,              -- np. 'allegro_api', 'manual_url', 'demo'
    name            TEXT NOT NULL,
    access_method   TEXT NOT NULL CHECK (access_method IN
                      ('official_api','affiliate_feed','public_data','public_page','manual','demo')),
    terms_url       TEXT,
    rate_limit_per_min INTEGER CHECK (rate_limit_per_min > 0),
    refresh_interval_min INTEGER NOT NULL DEFAULT 360 CHECK (refresh_interval_min > 0),
    status          TEXT NOT NULL DEFAULT 'disabled' CHECK (status IN ('active','paused','disabled','error')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE merchants (
    id              BIGSERIAL PRIMARY KEY,
    name            TEXT NOT NULL,
    domain          TEXT UNIQUE,
    trust_score     NUMERIC(3,2) CHECK (trust_score BETWEEN 0 AND 1),  -- NULL = nieznana
    trust_note      TEXT,
    is_excluded     BOOLEAN NOT NULL DEFAULT false,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Konkretny, porównywalny wariant produktu (kolor, pojemność, rozmiar).
CREATE TABLE product_variants (
    id              BIGSERIAL PRIMARY KEY,
    brand           TEXT,
    model           TEXT,
    name_normalized TEXT NOT NULL,
    category        TEXT,
    variant_attrs   JSONB NOT NULL DEFAULT '{}'::jsonb,  -- np. {"pojemnosc_gb":256,"kolor":"czarny"}
    gtin            TEXT UNIQUE CHECK (gtin ~ '^[0-9]{8,14}$'),   -- EAN/GTIN
    mpn             TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX product_variants_brand_mpn_uq ON product_variants (lower(brand), mpn) WHERE mpn IS NOT NULL;
CREATE INDEX product_variants_category_idx ON product_variants (category);

-- Czego pilnuje użytkownik (users powstanie w module kont; tu tylko klucz obcy).
CREATE TABLE tracked_products (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL,                     -- FK do users(id) po dodaniu tabeli users
    variant_id      BIGINT REFERENCES product_variants(id) ON DELETE SET NULL,
    query_text      TEXT,                                -- nazwa / model / słowa kluczowe
    source_url      TEXT,                                -- gdy dodano ręcznie po adresie
    max_price_grosze BIGINT CHECK (max_price_grosze > 0),
    min_discount_pct NUMERIC(5,2) CHECK (min_discount_pct BETWEEN 0 AND 100),
    alert_threshold SMALLINT NOT NULL DEFAULT 60 CHECK (alert_threshold BETWEEN 0 AND 100),
    exclude_words   TEXT,                                -- słowa oddzielone przecinkami; oferta z nimi jest pomijana
    is_active       BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (variant_id IS NOT NULL OR query_text IS NOT NULL OR source_url IS NOT NULL)
);
CREATE INDEX tracked_products_user_idx ON tracked_products (user_id) WHERE is_active;

-- Oferta = konkretny wariant u konkretnego sprzedawcy z konkretnego źródła.
CREATE TABLE offers (
    id              BIGSERIAL PRIMARY KEY,
    variant_id      BIGINT NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
    merchant_id     BIGINT NOT NULL REFERENCES merchants(id),
    source_id       BIGINT NOT NULL REFERENCES sources(id),
    external_id     TEXT NOT NULL,                       -- id oferty w źródle
    url             TEXT NOT NULL,
    title_raw       TEXT NOT NULL,
    match_method    TEXT NOT NULL CHECK (match_method IN ('gtin','mpn','model','fuzzy')),
    first_seen_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_id, external_id)
);
CREATE INDEX offers_variant_idx ON offers (variant_id);
CREATE INDEX offers_merchant_idx ON offers (merchant_id);

-- Każdy odczyt ceny. Nigdy nie nadpisujemy, tylko dopisujemy.
CREATE TABLE price_observations (
    id              BIGSERIAL PRIMARY KEY,
    offer_id        BIGINT NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
    scan_job_id     BIGINT,                              -- FK do scan_jobs(id) po dodaniu tabeli
    observed_at     TIMESTAMPTZ NOT NULL,                -- czas pobrania
    price_grosze    BIGINT NOT NULL CHECK (price_grosze > 0),
    shipping_grosze BIGINT CHECK (shipping_grosze >= 0), -- NULL = koszt dostawy nieznany
    total_grosze    BIGINT GENERATED ALWAYS AS (price_grosze + COALESCE(shipping_grosze, 0)) STORED,
    currency        CHAR(3) NOT NULL DEFAULT 'PLN',
    list_price_grosze BIGINT CHECK (list_price_grosze > 0), -- cena przekreślona: tylko informacyjnie
    availability    TEXT NOT NULL CHECK (availability IN
                      ('in_stock','limited','preorder','out_of_stock','unknown')),
    source_url      TEXT NOT NULL,
    raw_payload     JSONB,                               -- surowe dane do audytu
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (offer_id, observed_at)
);
CREATE INDEX price_obs_offer_time_idx ON price_observations (offer_id, observed_at DESC);

-- Wynik oceny: wszystko, co trzeba, by odtworzyć decyzję.
CREATE TABLE deal_scores (
    id              BIGSERIAL PRIMARY KEY,
    observation_id  BIGINT NOT NULL REFERENCES price_observations(id) ON DELETE CASCADE,
    algorithm_version TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('scored','needs_review','invalid')),
    score           SMALLINT NOT NULL CHECK (score BETWEEN 0 AND 100),
    confidence      NUMERIC(3,2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    level           TEXT NOT NULL,
    components      JSONB NOT NULL,                      -- składniki i kary
    reference_prices JSONB NOT NULL,                     -- mediany/minima użyte do porównań
    flags           TEXT[] NOT NULL DEFAULT '{}',
    explanation     TEXT NOT NULL,                       -- uzasadnienie po polsku
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (observation_id, algorithm_version)
);
CREATE INDEX deal_scores_score_idx ON deal_scores (score DESC, computed_at DESC);

-- Wysłane (lub próbowane) alerty. Pozwala unikać duplikatów i sprawdzić historię powiadomień.
CREATE TABLE alerts (
    id              BIGSERIAL PRIMARY KEY,
    deal_score_id   BIGINT REFERENCES deal_scores(id) ON DELETE CASCADE,  -- NULL = alert testowy
    channel         TEXT NOT NULL,                       -- 'telegram' | 'email' | 'log'
    status          TEXT NOT NULL CHECK (status IN ('sent','failed','skipped')),
    message         TEXT NOT NULL,
    error           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX alerts_score_idx ON alerts (deal_score_id);

-- Ustawienia zmieniane w panelu (np. numer WhatsApp). Klucze API widoczne tylko w bazie, nigdy w repozytorium.
CREATE TABLE app_settings (
    key             TEXT PRIMARY KEY,
    value           TEXT NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
