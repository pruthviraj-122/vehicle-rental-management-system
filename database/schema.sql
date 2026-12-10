-- Vehicle Rental Management System - MySQL 8 Normalized Schema
-- Database: vehicle_rental_db

CREATE DATABASE IF NOT EXISTS vehicle_rental_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE vehicle_rental_db;

-- 1. Users table (customers and administrators)
CREATE TABLE IF NOT EXISTS users (
    user_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    driver_license_no VARCHAR(50) NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
    status ENUM('active', 'inactive') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_users_email (email),
    UNIQUE KEY uq_users_driver_license (driver_license_no),
    KEY idx_users_role_status (role, status),
    CONSTRAINT chk_users_full_name CHECK (CHAR_LENGTH(TRIM(full_name)) >= 2),
    CONSTRAINT chk_users_email CHECK (email LIKE '%@%.%'),
    CONSTRAINT chk_users_driver_license CHECK (driver_license_no IS NULL OR CHAR_LENGTH(TRIM(driver_license_no)) >= 3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Vehicles table (cars and bikes)
CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    vehicle_type ENUM('car', 'bike') NOT NULL,
    brand VARCHAR(60) NOT NULL,
    model VARCHAR(80) NOT NULL,
    year SMALLINT UNSIGNED NOT NULL,
    registration_number VARCHAR(30) NOT NULL,
    category VARCHAR(50) NOT NULL,
    fuel_type ENUM('petrol', 'diesel', 'electric', 'hybrid') NOT NULL,
    transmission ENUM('manual', 'automatic') NOT NULL,
    seating_capacity TINYINT UNSIGNED NOT NULL DEFAULT 2,
    daily_rate DECIMAL(10, 2) NOT NULL,
    security_deposit DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    status ENUM('available', 'maintenance', 'inactive') NOT NULL DEFAULT 'available',
    image_url VARCHAR(255) NULL,
    description TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (vehicle_id),
    UNIQUE KEY uq_vehicles_registration (registration_number),
    KEY idx_vehicles_type_status (vehicle_type, status),
    KEY idx_vehicles_category (category),
    KEY idx_vehicles_fuel_transmission (fuel_type, transmission),
    KEY idx_vehicles_daily_rate (daily_rate),
    KEY idx_vehicles_brand_model (brand, model),
    CONSTRAINT chk_vehicles_year CHECK (year BETWEEN 1980 AND 2100),
    CONSTRAINT chk_vehicles_seating CHECK (seating_capacity >= 1),
    CONSTRAINT chk_vehicles_daily_rate CHECK (daily_rate > 0),
    CONSTRAINT chk_vehicles_deposit CHECK (security_deposit >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Bookings table
CREATE TABLE IF NOT EXISTS bookings (
    booking_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id INT UNSIGNED NOT NULL,
    vehicle_id INT UNSIGNED NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    total_days INT UNSIGNED NOT NULL,
    daily_rate_snapshot DECIMAL(10, 2) NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    booking_status ENUM('pending', 'confirmed', 'active', 'completed', 'cancelled', 'rejected') NOT NULL DEFAULT 'pending',
    pickup_location VARCHAR(150) NOT NULL DEFAULT 'Main Hub - Downtown',
    notes VARCHAR(500) NULL,
    cancelled_at DATETIME NULL,
    cancellation_reason VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (booking_id),
    KEY idx_bookings_user_created (user_id, created_at),
    KEY idx_bookings_user_status (user_id, booking_status),
    KEY idx_bookings_vehicle_dates (vehicle_id, booking_status, start_date, end_date),
    KEY idx_bookings_dates (start_date, end_date),
    KEY idx_bookings_status (booking_status),
    CONSTRAINT fk_bookings_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_bookings_vehicle
        FOREIGN KEY (vehicle_id) REFERENCES vehicles (vehicle_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_bookings_dates CHECK (end_date >= start_date),
    CONSTRAINT chk_bookings_days CHECK (total_days >= 1),
    CONSTRAINT chk_bookings_rate CHECK (daily_rate_snapshot > 0),
    CONSTRAINT chk_bookings_total CHECK (total_amount >= 0),
    CONSTRAINT chk_bookings_pickup CHECK (CHAR_LENGTH(TRIM(pickup_location)) >= 2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Payments table
CREATE TABLE IF NOT EXISTS payments (
    payment_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    booking_id INT UNSIGNED NOT NULL,
    user_id INT UNSIGNED NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    payment_method ENUM('card', 'upi', 'net_banking', 'cash') NOT NULL,
    payment_status ENUM('pending', 'paid', 'refunded', 'failed') NOT NULL DEFAULT 'pending',
    transaction_ref VARCHAR(100) NOT NULL,
    paid_at DATETIME NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (payment_id),
    UNIQUE KEY uq_payments_tx_ref (transaction_ref),
    KEY idx_payments_booking (booking_id),
    KEY idx_payments_booking_status (booking_id, payment_status),
    KEY idx_payments_user (user_id),
    KEY idx_payments_status (payment_status),
    KEY idx_payments_paid_at (paid_at),
    CONSTRAINT fk_payments_booking
        FOREIGN KEY (booking_id) REFERENCES bookings (booking_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_payments_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_payments_amount CHECK (amount > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Returns table (backticked because RETURNS is a reserved keyword in MySQL 8)
CREATE TABLE IF NOT EXISTS `returns` (
    return_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    booking_id INT UNSIGNED NOT NULL,
    processed_by INT UNSIGNED NOT NULL,
    actual_return_date DATETIME NOT NULL,
    odometer_reading INT UNSIGNED NULL,
    fuel_level ENUM('empty', 'quarter', 'half', 'three_quarters', 'full') NOT NULL DEFAULT 'full',
    vehicle_condition ENUM('excellent', 'good', 'minor_damage', 'major_damage') NOT NULL DEFAULT 'good',
    late_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    damage_fee DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    remarks TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (return_id),
    UNIQUE KEY uq_returns_booking (booking_id),
    KEY idx_returns_processed_by (processed_by),
    KEY idx_returns_date (actual_return_date),
    CONSTRAINT fk_returns_booking
        FOREIGN KEY (booking_id) REFERENCES bookings (booking_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_returns_admin
        FOREIGN KEY (processed_by) REFERENCES users (user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_returns_late_fee CHECK (late_fee >= 0),
    CONSTRAINT chk_returns_damage_fee CHECK (damage_fee >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Reviews table (only after completed rentals)
CREATE TABLE IF NOT EXISTS reviews (
    review_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    booking_id INT UNSIGNED NOT NULL,
    user_id INT UNSIGNED NOT NULL,
    vehicle_id INT UNSIGNED NOT NULL,
    rating TINYINT UNSIGNED NOT NULL,
    comment TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (review_id),
    UNIQUE KEY uq_reviews_booking (booking_id),
    KEY idx_reviews_vehicle_created (vehicle_id, created_at),
    KEY idx_reviews_user (user_id),
    CONSTRAINT fk_reviews_booking
        FOREIGN KEY (booking_id) REFERENCES bookings (booking_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_reviews_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_reviews_vehicle
        FOREIGN KEY (vehicle_id) REFERENCES vehicles (vehicle_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT chk_reviews_rating CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
