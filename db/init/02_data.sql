-- =====================================================================
--  Flight Reservation System - CMPE341 Database Design & Management
--  File   : db/init/02_data.sql
--  Purpose: Loads sample data (at least 3 records per table).
--  Test passwords: admins -> Admin123!   customers -> Customer123!
--  password_hash values are PBKDF2-SHA256 hashes produced by Werkzeug.
-- =====================================================================

-- APP_USER (ids 1-3 are admins, ids 4-7 are customers)
INSERT INTO app_user (username, password_hash, email, first_name, last_name,
                      role, created_at) VALUES
  ('admin', 'pbkdf2:sha256:600000$M5NEvilMsgPY7FAu$445e16298087a0eb1949068225d1efcebb8da0e17f7494e965b542af6d473078',
   'admin@flyres.com', 'Elif', 'Kaya', 'ADMIN', '2026-10-01 09:00'),
  ('mdemir', 'pbkdf2:sha256:600000$Nt6lQQlLRSwnKwTK$c904e8f79b522a25c8266f75aff2bc95d8baeb44b2a995abb0a98c430db8387e',
   'mehmet.demir@flyres.com', 'Mehmet', 'Demir', 'ADMIN', '2026-10-01 09:05'),
  ('zarslan', 'pbkdf2:sha256:600000$jIq5Q8288Fih1nuS$c7dc5e5a619a7a1c29e90f957aedfeb7b0b0a24d09d5fd3319cfb835c5e9b305',
   'zeynep.arslan@flyres.com', 'Zeynep', 'Arslan', 'ADMIN', '2026-10-02 10:30'),
  ('customer', 'pbkdf2:sha256:600000$rLsQQjjTTgfHnS76$be903009a5c06f93d9819c3ea1e6cd21c38e2fd61dc1fb412c9fdcc282250b61',
   'ayse.yildiz@example.com', 'Ayşe', 'Yıldız', 'CUSTOMER', '2026-10-15 18:42'),
  ('burak.celik', 'pbkdf2:sha256:600000$HU3XmIjIjB1Wz1PH$d7151c5048512839003f68c0577b8352767a09e92c124c30ee2dc6e5ea6bdbf3',
   'burak.celik@example.com', 'Burak', 'Çelik', 'CUSTOMER', '2026-10-20 12:10'),
  ('selin.aydin', 'pbkdf2:sha256:600000$RJESldy002P2KwDJ$4333bb1c37fbffc5f11190583f35b2e7a45cdee4b3145004d735f847e802bd6b',
   'selin.aydin@example.com', 'Selin', 'Aydın', 'CUSTOMER', '2026-10-28 21:03'),
  ('john.smith', 'pbkdf2:sha256:600000$YCPppjxvQAQyZEqe$1bfa9b1738e5de03a942148646f93931511e337690ea8cd6ef50de594c5088c0',
   'john.smith@example.co.uk', 'John', 'Smith', 'CUSTOMER', '2026-11-03 08:55');

-- ADMIN (subclass rows for users 1-3)
INSERT INTO admin (user_id, staff_no, job_title) VALUES
  (1, 'ADM001', 'System Administrator'),
  (2, 'ADM002', 'Flight Operations Manager'),
  (3, 'ADM003', 'Reservation Supervisor');

-- CUSTOMER (subclass rows for users 4-7)
INSERT INTO customer (user_id, phone, birth_date, loyalty_points) VALUES
  (4, '+90 532 111 22 33', '1998-04-12', 1250),
  (5, '+90 533 222 33 44', '2001-09-30',  300),
  (6, '+90 535 333 44 55', '1995-01-17',    0),
  (7, '+44 7700 900123',   '1988-06-05',  800);

-- AIRLINE
INSERT INTO airline (airline_code, airline_name, country) VALUES
  ('TK', 'Turkish Airlines', 'Türkiye'),
  ('PC', 'Pegasus Airlines', 'Türkiye'),
  ('VF', 'AJet',             'Türkiye'),
  ('LH', 'Lufthansa',        'Germany');

-- AIRPORT
INSERT INTO airport (airport_code, airport_name, city, country) VALUES
  ('ESB', 'Esenboğa International Airport',      'Ankara',    'Türkiye'),
  ('IST', 'Istanbul Airport',                    'Istanbul',  'Türkiye'),
  ('SAW', 'Sabiha Gökçen International Airport', 'Istanbul',  'Türkiye'),
  ('ADB', 'Adnan Menderes Airport',              'Izmir',     'Türkiye'),
  ('AYT', 'Antalya Airport',                     'Antalya',   'Türkiye'),
  ('FRA', 'Frankfurt Airport',                   'Frankfurt', 'Germany'),
  ('LHR', 'Heathrow Airport',                    'London',    'United Kingdom');

-- AIRCRAFT (ids 1-5)
INSERT INTO aircraft (registration_no, model, business_seats, economy_seats,
                      airline_code) VALUES
  ('TC-JRA', 'Airbus A321neo',    12, 168, 'TK'),
  ('TC-JHA', 'Boeing 737-800',    12, 144, 'TK'),
  ('TC-RBA', 'Airbus A320neo',     0, 186, 'PC'),
  ('TC-AJA', 'Boeing 737 MAX 8',   0, 186, 'VF'),
  ('D-AINA', 'Airbus A320neo',    12, 150, 'LH');

-- FLIGHT (ids 1-9); times are Turkiye time (UTC+3)
INSERT INTO flight (flight_no, origin_code, destination_code, departure_time,
                    arrival_time, economy_price, business_price, status,
                    aircraft_id, managed_by) VALUES
  ('TK2124', 'ESB', 'IST', '2026-12-18 08:30', '2026-12-18 09:40',
             1850.00,  4200.00, 'SCHEDULED', 1, 1),
  ('TK2125', 'IST', 'ESB', '2026-12-18 19:00', '2026-12-18 20:10',
             1750.00,  4100.00, 'SCHEDULED', 1, 1),
  ('PC2012', 'SAW', 'ADB', '2026-12-19 10:15', '2026-12-19 11:25',
             1199.99,     NULL, 'SCHEDULED', 3, 2),
  ('VF3041', 'ESB', 'AYT', '2026-12-20 07:45', '2026-12-20 09:00',
             1399.00,     NULL, 'SCHEDULED', 4, 2),
  ('TK1523', 'IST', 'FRA', '2026-12-21 13:20', '2026-12-21 16:30',
             6500.00, 15500.00, 'SCHEDULED', 2, 1),
  ('LH1301', 'FRA', 'IST', '2026-12-22 11:05', '2026-12-22 14:10',
             7200.00, 16800.00, 'SCHEDULED', 5, 3),
  ('TK1980', 'IST', 'LHR', '2026-12-23 09:00', '2026-12-23 13:05',
             8900.00, 21000.00, 'DELAYED',   2, 3),
  ('VF3042', 'AYT', 'ESB', '2026-12-27 21:30', '2026-12-27 22:45',
             1299.00,     NULL, 'SCHEDULED', 4, 2),
  ('TK2126', 'ESB', 'IST', '2026-11-20 08:30', '2026-11-20 09:40',
             1650.00,  3900.00, 'ARRIVED',   1, 1);

-- BOOKING (ids 1-7)
INSERT INTO booking (booking_ref, booking_date, status, payment_method,
                     customer_id) VALUES
  ('A7K2QX', '2026-11-02 14:25', 'CONFIRMED', 'CREDIT_CARD',   4),
  ('B3M9TZ', '2026-11-05 09:10', 'CONFIRMED', 'DEBIT_CARD',    5),
  ('C8P4LW', '2026-11-10 20:45', 'CONFIRMED', 'CREDIT_CARD',   7),
  ('D5R1NV', '2026-11-12 11:30', 'CANCELLED', 'CREDIT_CARD',   6),
  ('E2H6JS', '2026-11-01 08:00', 'CONFIRMED', 'BANK_TRANSFER', 4),
  ('F9T3GB', '2026-11-15 16:20', 'CONFIRMED', 'CREDIT_CARD',   6),
  ('G4W8KD', '2026-11-18 13:05', 'CONFIRMED', 'CREDIT_CARD',   7);

-- PASSENGER (ids 1-7)
INSERT INTO passenger (first_name, last_name, passport_no, nationality,
                       birth_date, gender) VALUES
  ('Ayşe',  'Yıldız', 'U12345678', 'Türkiye',        '1998-04-12', 'F'),
  ('Mert',  'Yıldız', 'U23456789', 'Türkiye',        '2015-08-03', 'M'),
  ('Burak', 'Çelik',  'U34567890', 'Türkiye',        '2001-09-30', 'M'),
  ('Selin', 'Aydın',  'U45678901', 'Türkiye',        '1995-01-17', 'F'),
  ('John',  'Smith',  '533112244', 'United Kingdom', '1988-06-05', 'M'),
  ('Emma',  'Smith',  '533998877', 'United Kingdom', '1990-11-21', 'F'),
  ('Lukas', 'Müller', 'C01X00T47', 'Germany',        '1985-02-14', 'M');

-- TICKET (booking 4 was cancelled, so its seat was released -> seat_no NULL)
INSERT INTO ticket (booking_id, passenger_id, flight_id, cabin_class, seat_no,
                    price) VALUES
  (1, 1, 1, 'ECONOMY',  '12A',  1850.00),
  (1, 2, 1, 'ECONOMY',  '12B',  1850.00),
  (1, 1, 2, 'ECONOMY',  '14A',  1750.00),
  (1, 2, 2, 'ECONOMY',  '14B',  1750.00),
  (2, 3, 4, 'ECONOMY',  '7C',   1399.00),
  (3, 5, 7, 'BUSINESS', '2A',  21000.00),
  (3, 6, 7, 'BUSINESS', '2C',  21000.00),
  (4, 4, 3, 'ECONOMY',  NULL,   1199.99),
  (5, 1, 9, 'ECONOMY',  '15F',  1650.00),
  (6, 4, 5, 'ECONOMY',  '21D',  6500.00),
  (7, 7, 6, 'BUSINESS', '1C',  16800.00);
