-- Sample Seed Data for Vehicle Rental Management System
-- Password for Admin (admin@velorent.com): Admin@123
-- Password for Customers (aarav@example.com, maya@example.com): Customer@123

USE vehicle_rental_db;

INSERT INTO users (full_name, email, phone, driver_license_no, password_hash, role, status) VALUES
(
    'Fleet Administrator',
    'admin@velorent.com',
    '+91-9800000001',
    'ADM-DL-0001',
    'scrypt:32768:8:1$lIvYecEIQTcfQ4VF$b33729071315f18c27d8c981a2b86def1f08cb3240496d403736f91ade94ff2e4fab11f2937803a0d233dc4bdcb6fea262a286668dad0d9b91d5580335cfb26a',
    'admin',
    'active'
),
(
    'Aarav Sharma',
    'aarav@example.com',
    '+91-9876543210',
    'KA01-20210045123',
    'scrypt:32768:8:1$wm8OXKRoKLHUXuY4$c851e18072dd167c741d04949f460829ebead94a98b797cc1eee4031f62823be3e76de114955383c4be9d489480f9be38e41fd4531a1fcbfadd0ebfb9445fa51',
    'customer',
    'active'
),
(
    'Maya Nair',
    'maya@example.com',
    '+91-9876501234',
    'MH12-20220089411',
    'scrypt:32768:8:1$IoU8Rd1eIH1qnIFj$5026f74af7a6587d357676d4610b2d68a9c6f86bf405afd0ed384c02b3e5a6bb8c3b951a66c76d7bf6155381299109c8c92cec34787b61fac38227c3b791c863',
    'customer',
    'active'
);

-- Sample Cars (6) and Bikes (6)
INSERT INTO vehicles (
    vehicle_type, brand, model, year, registration_number, category,
    fuel_type, transmission, seating_capacity, daily_rate, security_deposit,
    status, image_url, description
) VALUES
(
    'car', 'Toyota', 'Camry Hybrid', 2025, 'KA-01-VR-1001', 'Sedan',
    'hybrid', 'automatic', 5, 85.00, 300.00,
    'available', '/static/images/car-sedan.jpg',
    'Executive hybrid sedan offering quiet cabin comfort, adaptive cruise control, and exceptional fuel efficiency for city or highway travel.'
),
(
    'car', 'Hyundai', 'Tucson AWD', 2025, 'KA-01-VR-1002', 'SUV',
    'diesel', 'automatic', 5, 95.00, 350.00,
    'available', '/static/images/car-suv.jpg',
    'Spacious all-wheel-drive SUV with panoramic sunroof, dual-zone climate control, and generous luggage room for weekend getaways.'
),
(
    'car', 'Tesla', 'Model 3 Long Range', 2025, 'KA-01-VR-1003', 'Electric',
    'electric', 'automatic', 5, 115.00, 400.00,
    'available', '/static/images/car-electric.jpg',
    'Zero-emission electric sports sedan with 500+ km range, autopilot hardware, and instant acceleration.'
),
(
    'car', 'Volkswagen', 'Polo GT', 2024, 'KA-01-VR-1004', 'Hatchback',
    'petrol', 'automatic', 5, 55.00, 200.00,
    'available', '/static/images/car-hatchback.svg',
    'Nimble turbocharged hatchback ideal for tight urban streets, effortless parking, and spirited daily commutes.'
),
(
    'car', 'Mahindra', 'XUV700', 2025, 'KA-01-VR-1005', 'SUV',
    'diesel', 'manual', 7, 105.00, 350.00,
    'available', '/static/images/car-suv.jpg',
    'Full-size 7-seater touring SUV equipped with ADAS safety suite, roof rails, and comfortable third-row seating.'
),
(
    'car', 'Honda', 'Civic Touring', 2024, 'KA-01-VR-1006', 'Sedan',
    'petrol', 'automatic', 5, 75.00, 250.00,
    'maintenance', '/static/images/car-sedan.jpg',
    'Refined touring sedan with leather interior, Apple CarPlay/Android Auto, and precision handling. Currently in scheduled service.'
),
(
    'bike', 'Royal Enfield', 'Interceptor 650', 2025, 'KA-01-BK-2001', 'Cruiser',
    'petrol', 'manual', 2, 38.00, 150.00,
    'available', '/static/images/bike-cruiser.svg',
    'Parallel-twin classic roadster delivering smooth torque, upright ergonomics, and timeless highway cruising character.'
),
(
    'bike', 'Yamaha', 'YZF-R3', 2025, 'KA-01-BK-2002', 'Sport',
    'petrol', 'manual', 2, 42.00, 175.00,
    'available', '/static/images/bike-sport.jpg',
    'Lightweight twin-cylinder sportbike featuring ABS, USD forks, and sharp cornering agility.'
),
(
    'bike', 'BMW', 'G 310 GS', 2024, 'KA-01-BK-2003', 'Adventure',
    'petrol', 'manual', 2, 48.00, 200.00,
    'available', '/static/images/bike-adventure.jpg',
    'Versatile adventure tourer built for broken tarmac, mountain passes, and long-distance comfort with luggage rack.'
),
(
    'bike', 'Ather', '450X Pro', 2025, 'KA-01-BK-2004', 'Electric Scooter',
    'electric', 'automatic', 2, 22.00, 80.00,
    'available', '/static/images/bike-scooter.jpg',
    'Smart electric urban scooter with Google Maps dashboard, warp mode acceleration, and fast charging.'
),
(
    'bike', 'Vespa', 'Elegante 150', 2024, 'KA-01-BK-2005', 'Scooter',
    'petrol', 'automatic', 2, 20.00, 75.00,
    'available', '/static/images/bike-scooter.jpg',
    'Iconic Italian-styled city scooter with effortless twist-and-go CVT transmission and under-seat storage.'
),
(
    'bike', 'Kawasaki', 'Ninja 650', 2024, 'KA-01-BK-2006', 'Sport',
    'petrol', 'manual', 2, 55.00, 220.00,
    'inactive', '/static/images/bike-sport.jpg',
    'Middleweight sport-touring motorcycle with TFT display and dual-channel ABS.'
);

-- Sample Bookings, Payments, Returns, and Reviews
INSERT INTO bookings (
    user_id, vehicle_id, start_date, end_date, total_days,
    daily_rate_snapshot, total_amount, booking_status, pickup_location, notes
) VALUES
(
    2, 1, DATE_SUB(CURDATE(), INTERVAL 10 DAY), DATE_SUB(CURDATE(), INTERVAL 8 DAY), 3,
    85.00, 255.00, 'completed', 'Main Hub - Downtown', 'Airport pickup request'
),
(
    2, 7, DATE_ADD(CURDATE(), INTERVAL 3 DAY), DATE_ADD(CURDATE(), INTERVAL 5 DAY), 3,
    38.00, 114.00, 'confirmed', 'Main Hub - Downtown', 'Helmet size L included'
),
(
    3, 3, DATE_ADD(CURDATE(), INTERVAL 7 DAY), DATE_ADD(CURDATE(), INTERVAL 9 DAY), 3,
    115.00, 345.00, 'pending', 'Tech Park Station', 'Need charging cable'
);

INSERT INTO payments (
    booking_id, user_id, amount, payment_method, payment_status, transaction_ref, paid_at
) VALUES
(1, 2, 255.00, 'card', 'paid', 'TXN-SEED-10001', DATE_SUB(NOW(), INTERVAL 10 DAY)),
(2, 2, 114.00, 'upi', 'paid', 'TXN-SEED-10002', DATE_SUB(NOW(), INTERVAL 1 DAY)),
(3, 3, 345.00, 'card', 'paid', 'TXN-SEED-10003', NOW());

INSERT INTO `returns` (
    booking_id, processed_by, actual_return_date, odometer_reading,
    fuel_level, vehicle_condition, late_fee, damage_fee, remarks
) VALUES
(
    1, 1, DATE_SUB(NOW(), INTERVAL 8 DAY), 18420,
    'full', 'excellent', 0.00, 0.00, 'Returned clean with full tank.'
);

INSERT INTO reviews (
    booking_id, user_id, vehicle_id, rating, comment
) VALUES
(
    1, 2, 1, 5, 'Spotless Camry Hybrid! Smooth pickup, great mileage, and effortless return process.'
);
