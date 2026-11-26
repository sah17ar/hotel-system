-- Hotel Reservation System - database schema (SQLite version for online hosting)
-- The app runs this automatically the first time it starts (creates hotel.db).

CREATE TABLE rooms (
    roomno    INTEGER      PRIMARY KEY,
    roomtype  VARCHAR(20)  NOT NULL CHECK (roomtype IN ('single','double','suite')),
    floor     INTEGER      NOT NULL,
    price     INTEGER      NOT NULL CHECK (price > 0),
    status    VARCHAR(20)  NOT NULL DEFAULT 'active' CHECK (status IN ('active','maintenance'))
);

CREATE TABLE guests (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   VARCHAR(50)  NOT NULL,
    city   VARCHAR(30)  NULL,
    phone  VARCHAR(15)  NULL
);

CREATE TABLE reservations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    guestid     INTEGER      NOT NULL REFERENCES guests(id),
    roomno      INTEGER      NOT NULL REFERENCES rooms(roomno),
    checkin     DATE         NOT NULL,
    checkout    DATE         NOT NULL,
    nights      INTEGER GENERATED ALWAYS AS
                (CAST(julianday(checkout) - julianday(checkin) AS INTEGER)) VIRTUAL,
    price       INTEGER      NOT NULL,            -- price per night at booking time
    total       INTEGER      NOT NULL,            -- nights * price
    finaltotal  INTEGER      NOT NULL,            -- after long-stay discount
    status      VARCHAR(20)  NOT NULL DEFAULT 'booked'
                CHECK (status IN ('booked','checked_in','checked_out','cancelled')),
    createdat   TIMESTAMP    NOT NULL,
    CHECK (checkout > checkin)
);

-- ---------- sample data (from the original project) ----------
INSERT INTO rooms (roomno, roomtype, floor, price) VALUES
(101,'single',1,50),
(102,'single',1,50),
(103,'double',1,80),
(201,'double',2,85),
(202,'suite',2,180),
(301,'suite',3,210);

INSERT INTO guests (id, name, city, phone) VALUES
(1,'ahmed','erbil','07501234567'),
(2,'sara','baghdad','07709876543'),
(3,'aso','suli','07504567890'),
(4,'naz','erbil','07511112222'),
(5,'ali','duhok','07502223333');

-- sample reservations are added by app.py relative to today's date
