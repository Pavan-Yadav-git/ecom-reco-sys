"""Deterministic, reproducible seed dataset for ecom-reco-sys.

Creates:
- 2 roles (admin, customer)
- 8 categories & 12 featured brands
- 120 realistic products with rich descriptions, attributes, tags, prices, discounts, ratings
- 1 admin account + 1 demo shopper account + 16 simulated shopper personas
- Deterministic historical views, clicks, wishlists, carts, and multi-item orders
  containing realistic co-purchase bundles (for FBT / item similarity / evaluation)
- Precomputed 384-d embeddings via EmbeddingService (uses all-MiniLM-L6-v2 when enabled,
  otherwise explicit deterministic fallback vectorizer)
"""
from __future__ import annotations

import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy.orm import Session

from app import models  # noqa: F401
from app.api.deps import get_or_create_reco_config
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.embeddings.service import embedding_service
from app.models.analytics import SearchLog, UserEvent
from app.models.catalog import Brand, Category, Product, ProductImage
from app.models.commerce import Cart, Order, OrderItem, Wishlist
from app.models.user import Role, User, UserPreference
from app.services.ingestion_service import slugify

RNG_SEED = 20261227

CATEGORIES: List[Tuple[str, str, str]] = [
    ("Audio & Headphones", "audio-headphones", "Wireless headphones, earbuds, studio monitors, and speakers"),
    ("Laptops & Computing", "laptops-computing", "Ultrabooks, mechanical keyboards, docks, and monitors"),
    ("Smart Home", "smart-home", "Lighting, hubs, security cameras, and connected home gear"),
    ("Wearables & Fitness", "wearables-fitness", "Smartwatches, fitness bands, recovery gear, and sensors"),
    ("Photography & Video", "photography-video", "Mirrorless accessories, tripods, microphones, and lighting"),
    ("Running & Footwear", "running-footwear", "Road runners, trail shoes, socks, and performance apparel"),
    ("Kitchen & Coffee", "kitchen-coffee", "Pour-over kettles, grinders, espresso tools, and appliances"),
    ("Travel & Everyday Carry", "travel-everyday-carry", "Backpacks, sleeves, organizers, and insulated bottles"),
]

BRANDS: List[Tuple[str, str, bool]] = [
    ("SoundForge", "soundforge", True),
    ("NordicByte", "nordicbyte", True),
    ("LumenHome", "lumenhome", True),
    ("PulseTrack", "pulsetrack", True),
    ("OptiFrame", "optiframe", True),
    ("StrideLab", "stridelab", True),
    ("BrewCraft", "brewcraft", True),
    ("NomadPack", "nomadpack", True),
    ("AeroTech", "aerotech", True),
    ("KeyMatrix", "keymatrix", False),
    ("ClearTone", "cleartone", False),
    ("PeakGear", "peakgear", False),
]

CATALOG_TEMPLATES: Dict[str, List[Tuple[str, str, float, str, List[str]]]] = {
    "audio-headphones": [
        ("QuietWave Pro ANC Over-Ear Headphones", "SoundForge", 249.0, "Active noise cancelling Bluetooth 5.3 headphones with 40-hour battery and memory foam cushions.", ["wireless", "anc", "bluetooth", "travel"]),
        ("StudioAir Open-Back Reference Headphones", "ClearTone", 189.0, "Precision 50mm planar drivers for accurate mixing, mastering, and critical home listening.", ["studio", "wired", "open-back"]),
        ("AeroBuds Lite True Wireless Earbuds", "AeroTech", 89.0, "Compact sweat-resistant earbuds with transparency mode, crisp mics, and USB-C fast charging.", ["earbuds", "wireless", "workout"]),
        ("PulseBass Portable Bluetooth Speaker", "SoundForge", 119.0, "IP67 waterproof outdoor speaker delivering 360-degree room-filling stereo sound.", ["speaker", "waterproof", "bluetooth"]),
        ("EchoBar Compact Desktop Soundbar", "ClearTone", 139.0, "Low-profile USB-C and optical soundbar engineered for crisp desk audio and calls.", ["soundbar", "desk", "usb-c"]),
        ("Silencio Replacement Ear Pads (Pair)", "SoundForge", 29.0, "Cooling gel memory-foam ear cushions compatible with QuietWave series headphones.", ["accessory", "cushions", "audio"]),
        ("HardShell Headphone Travel Case", "NomadPack", 34.0, "Crush-resistant EVA case with mesh cable pocket for full-size over-ear headphones.", ["case", "travel", "protection"]),
        ("Braided 3.5mm Audio Cable 2m", "ClearTone", 19.0, "Gold-plated tangle-free auxiliary audio cable for zero-latency studio monitoring.", ["cable", "wired", "accessory"]),
        ("VocalPod USB Condenser Microphone", "OptiFrame", 129.0, "Cardioid podcast and streaming mic with onboard mute button and gain dial.", ["microphone", "usb", "streaming"]),
        ("Foam Acoustic Mic Pop Filter", "OptiFrame", 18.0, "Dual-layer plosive filter clamp that improves vocal clarity for home recording.", ["mic", "accessory", "recording"]),
        ("HiFi DAC USB-C Dongle Amplifier", "AeroTech", 59.0, "32-bit portable digital-to-analog converter driving high-impedance headphones cleanly.", ["dac", "audiophile", "usb-c"]),
        ("RoomFill Smart Bookshelf Speakers", "LumenHome", 279.0, "Paired active bookshelf speakers with Wi-Fi streaming, warm wood finish, and EQ presets.", ["speakers", "hifi", "wifi"]),
        ("ClipFit Sport Bone-Conduction Headset", "PulseTrack", 109.0, "Open-ear titanium frame headset keeping runners aware of surrounding traffic.", ["running", "open-ear", "sport"]),
        ("DeskStand Aluminum Headphone Holder", "KeyMatrix", 32.0, "Weighted matte-anodized desk stand with silicone cradle to preserve headband shape.", ["stand", "desk", "aluminum"]),
        ("QuietWave Sleep Earbuds Mini", "SoundForge", 149.0, "Ultra-slim side-sleeper earbuds offering passive noise masking and gentle alarm tones.", ["sleep", "earbuds", "comfort"]),
    ],
    "laptops-computing": [
        ("NordicBook 14 Ultrabook 16GB/512GB", "NordicByte", 1099.0, "Featherweight aluminum laptop with 14-inch 2.8K display, silent cooling, and 15-hour battery.", ["laptop", "ultrabook", "work"]),
        ("KeyMatrix 75% Hot-Swap Mechanical Keyboard", "KeyMatrix", 159.0, "Gasket-mounted wireless mechanical keyboard with PBT keycaps and lubricated tactile switches.", ["keyboard", "mechanical", "wireless"]),
        ("KeyMatrix Low-Profile Tactile Keycap Set", "KeyMatrix", 49.0, "Double-shot PBT replacement keycaps in minimalist slate and warm sand colorway.", ["keycaps", "keyboard", "accessory"]),
        ("ErgoLift Adjustable Aluminum Laptop Stand", "NordicByte", 54.0, "Foldable dual-hinge riser elevating notebooks to eye level for ergonomic posture.", ["stand", "ergonomic", "desk"]),
        ("ThunderHub 11-in-1 USB-C Dock", "AeroTech", 119.0, "Dual 4K HDMI, Gigabit Ethernet, SD reader, and 100W pass-through charging dock.", ["dock", "usb-c", "hub"]),
        ("GlidePrecision Wireless Ergonomic Mouse", "NordicByte", 79.0, "Multi-device contoured mouse featuring silent clicks and 4000 DPI glass-tracking sensor.", ["mouse", "wireless", "ergonomic"]),
        ("WoolFelt 14-inch Laptop Sleeve", "NomadPack", 42.0, "Slim weather-resistant sleeve with magnetic flap and soft microfiber lining.", ["sleeve", "laptop", "travel"]),
        ("UltraView 27-inch 4K IPS Monitor", "NordicByte", 399.0, "Color-accurate 99% sRGB display with USB-C single-cable power and slim bezels.", ["monitor", "4k", "ips"]),
        ("DeskMat Merino Wool Extended Pad", "KeyMatrix", 44.0, "Large anti-slip desk mat cushioning wrists and muting keyboard acoustics.", ["desk-mat", "workspace", "minimal"]),
        ("GaN 100W 3-Port Fast Wall Charger", "AeroTech", 64.0, "Compact gallium nitride charger powering laptop, tablet, and phone simultaneously.", ["charger", "gan", "usb-c"]),
        ("Braided 240W USB-C Cable 2m", "AeroTech", 24.0, "High-power e-marked USB-C cable with reinforced aluminum connectors.", ["cable", "usb-c", "fast-charge"]),
        ("PrivacyShield 14-inch Magnetic Screen Filter", "NordicByte", 39.0, "Snap-on anti-glare micro-louver filter protecting on-screen work in cafes.", ["privacy", "laptop", "accessory"]),
        ("ProNVMe 2TB External SSD USB4", "AeroTech", 189.0, "Pocket-sized rugged solid-state drive with 2000 MB/s read speed for video editors.", ["ssd", "storage", "portable"]),
        ("Coiled Aviator Keyboard Cable", "KeyMatrix", 38.0, "Custom double-sleeved USB-C keyboard cable with detachable matte connector.", ["cable", "keyboard", "desk"]),
        ("CleanKit Microfiber Screen Care Spray", "NordicByte", 16.0, "Alcohol-free streak-free lens and monitor cleaning kit with plush cloth.", ["cleaning", "monitor", "care"]),
    ],
    "smart-home": [
        ("LumenGlow Matter Smart LED Bulb (4-Pack)", "LumenHome", 59.0, "Tunable warm-to-cool RGBW bulbs compatible with Matter, Thread, and local schedules.", ["lighting", "matter", "smart-bulb"]),
        ("LumenStrip Ambient Desk Lightbar 2m", "LumenHome", 49.0, "Diffused LED bias strip reducing eye strain behind monitors and TV consoles.", ["led", "desk", "ambient"]),
        ("HomeCore Thread Smart Hub", "LumenHome", 79.0, "Local-first bridge connecting sensors, plugs, and lights with encrypted automations.", ["hub", "matter", "automation"]),
        ("SenseAir Indoor Air Quality Monitor", "LumenHome", 99.0, "Real-time PM2.5, CO2, humidity, and temperature tracker with crisp e-ink readout.", ["air-quality", "sensor", "health"]),
        ("VoltPlug Energy-Monitoring Smart Outlet (2-Pack)", "AeroTech", 36.0, "Track appliance wattage and schedule off-peak power directly from the app.", ["plug", "energy", "smart-home"]),
        ("GuardView 2K Indoor Pan-Tilt Camera", "OptiFrame", 84.0, "Crisp night-vision camera with privacy shutter and local microSD recording.", ["camera", "security", "wifi"]),
        ("ClimateSync Smart Wi-Fi Thermostat", "LumenHome", 169.0, "Adaptive scheduling thermostat engineered to trim heating and cooling waste.", ["thermostat", "energy", "climate"]),
        ("DoorPulse Magnetic Contact Sensor (3-Pack)", "LumenHome", 42.0, "Discreet peel-and-stick sensors triggering entry alerts and lighting routines.", ["sensor", "security", "automation"]),
        ("HaloDesk Architect Smart Clamp Lamp", "LumenHome", 129.0, "High-CRI dimmable task lamp with glare-free optics and auto-brightness mode.", ["lamp", "desk", "workspace"]),
        ("AquaStop Smart Water Leak Detector", "PeakGear", 34.0, "Instant audible alarm and mobile alert for under-sink and laundry leaks.", ["sensor", "leak", "safety"]),
        ("QuietMist Ultrasonic Smart Humidifier", "LumenHome", 74.0, "Top-fill cool-mist humidifier maintaining target bedroom humidity automatically.", ["humidifier", "bedroom", "air"]),
        ("DimTouch Wireless Wall Scene Switch", "LumenHome", 29.0, "Battery-powered magnetic rotary dimmer mounting anywhere without wiring.", ["switch", "dimmer", "lighting"]),
        ("CableTidy Under-Desk Mesh Tray", "KeyMatrix", 32.0, "No-drill steel cable raceway hiding power strips and laptop bricks cleanly.", ["cable-management", "desk", "tidy"]),
        ("TempProbe Smart Room Sensor", "LumenHome", 28.0, "Compact wireless temperature and humidity sensor pairing with ClimateSync.", ["sensor", "climate", "home"]),
        ("AutoBlind Smart Roller Motor", "LumenHome", 119.0, "Quiet solar-assisted motorized blind controller with sunrise automation.", ["blinds", "automation", "solar"]),
    ],
    "wearables-fitness": [
        ("PulseWatch 2 GPS Multisport Smartwatch", "PulseTrack", 299.0, "AMOLED sapphire smartwatch tracking dual-band GPS, HRV, sleep stages, and recovery.", ["smartwatch", "gps", "fitness"]),
        ("PulseBand Air Screenless Recovery Tracker", "PulseTrack", 129.0, "Lightweight fabric strap monitoring resting heart rate, strain, and sleep quality.", ["tracker", "sleep", "recovery"]),
        ("Silicone Sport Watch Band 22mm", "PulseTrack", 24.0, "Breathable perforated strap built for sweat-heavy running and swimming sessions.", ["band", "watch", "accessory"]),
        ("FlexLoop Nylon Watch Strap 22mm", "PulseTrack", 28.0, "Hook-and-loop woven strap offering micro-adjustable all-day comfort.", ["band", "nylon", "watch"]),
        ("AeroScale Smart Body Composition Scale", "PulseTrack", 69.0, "Tempered glass Wi-Fi scale measuring weight trends, BMI, and muscle balance.", ["scale", "health", "wifi"]),
        ("PulseDock Magnetic Watch Fast Charger", "AeroTech", 32.0, "Weighted USB-C magnetic charging puck refilling PulseWatch in 45 minutes.", ["charger", "watch", "usb-c"]),
        ("ThermoMat Non-Slip Cork Yoga Mat", "PeakGear", 64.0, "Eco-harvested natural cork grip mat providing joint cushioning for hot yoga.", ["yoga", "mat", "recovery"]),
        ("DeepRoll Textured Foam Recovery Roller", "PeakGear", 34.0, "High-density myofascial roller releasing calf, hamstring, and upper-back tension.", ["recovery", "mobility", "gym"]),
        ("SpeedRope Weighted Jump Rope", "PeakGear", 29.0, "Ball-bearing adjustable cable rope for cardio conditioning and footwork drills.", ["cardio", "workout", "gym"]),
        ("LoopPro Fabric Resistance Band Set", "PeakGear", 26.0, "Five non-rolling woven bands supporting warmups, glute work, and mobility.", ["bands", "strength", "home-gym"]),
        ("HydroFlask 750ml Insulated Sport Bottle", "NomadPack", 36.0, "Double-wall stainless steel bottle keeping drinks cold for 24 hours on runs.", ["bottle", "hydration", "insulated"]),
        ("HeartSync Chest Strap Monitor", "PulseTrack", 79.0, "ECG-accurate ANT+ and Bluetooth chest strap for interval training precision.", ["heart-rate", "training", "gps"]),
        ("WatchGuard Tempered Glass Protector (2-Pack)", "PulseTrack", 16.0, "Anti-scratch curved sapphire-grade film preserving AMOLED touch sensitivity.", ["protector", "watch", "accessory"]),
        ("GripBottle Gym Shaker 600ml", "PeakGear", 19.0, "Leakproof BPA-free shaker with silent mixing grate for post-workout protein.", ["shaker", "gym", "hydration"]),
        ("PercussMini Travel Massage Gun", "PeakGear", 119.0, "Quiet brushless pocket massager with four interchangeable recovery heads.", ["massage", "recovery", "travel"]),
    ],
    "photography-video": [
        ("OptiPod Carbon Fiber Travel Tripod", "OptiFrame", 179.0, "Compact 1.1kg five-section tripod with Arca-Swiss ball head for landscapes and vlogging.", ["tripod", "carbon", "travel"]),
        ("KeyLight Bi-Color LED Video Panel", "OptiFrame", 119.0, "Flicker-free 2700K-6500K softbox light ideal for YouTube, streams, and calls.", ["lighting", "video", "studio"]),
        ("ClipMic Dual Wireless Lavalier System", "OptiFrame", 149.0, "Ultra-compact dual transmitter wireless mic kit with noise reduction charging case.", ["microphone", "wireless", "video"]),
        ("SwiftSD 128GB UHS-II V90 Card", "AeroTech", 89.0, "300 MB/s cinema-grade SD card handling 4K 120fps bursts without frame drops.", ["sd-card", "storage", "camera"]),
        ("LensWrap Padded Camera Sling 6L", "NomadPack", 89.0, "Weatherproof crossbody bag with customizable dividers for mirrorless body plus two lenses.", ["bag", "sling", "camera"]),
        ("ClearND Variable ND Filter 67mm", "OptiFrame", 69.0, "Multi-coated Japanese glass filter controlling exposure smoothly for bright daylight video.", ["filter", "lens", "video"]),
        ("DeskArm Overhead Camera Mount", "OptiFrame", 59.0, "Rigid steel C-clamp boom arm supporting top-down product and tutorial shots.", ["mount", "overhead", "desk"]),
        ("PowerBank 20000mAh PD 65W", "AeroTech", 74.0, "Airline-safe high-capacity battery powering cameras, microphones, and laptops on location.", ["power-bank", "battery", "travel"]),
        ("SensorBlower Air Dust Cleaning Kit", "OptiFrame", 22.0, "Anti-static silicone rocket blower, lens pen, and individually wrapped swabs.", ["cleaning", "lens", "camera"]),
        ("QuickPlate Arca-Swiss Release Clamp", "OptiFrame", 29.0, "Precision CNC aluminum quick-release plate locking securely onto tripods and straps.", ["plate", "tripod", "accessory"]),
        ("ColdShoe Mini Fill Light RGB", "OptiFrame", 49.0, "Magnetic pocket LED cube adding subtle rim lighting or color accents on the go.", ["lighting", "portable", "rgb"]),
        ("FlexGrip Phone & Compact Camera Tripod", "OptiFrame", 32.0, "Bendable rubberized legs wrapping around railings for creative angles.", ["tripod", "vlogging", "mobile"]),
        ("WristLink Quick-Release Camera Strap", "NomadPack", 26.0, "Strong Dyneema anchor loop wrist strap preventing accidental mirrorless drops.", ["strap", "camera", "safety"]),
        ("CardVault Weatherproof Memory Case", "NomadPack", 21.0, "Hard silicone-lined wallet storing 12 SD and microSD cards safely.", ["case", "sd-card", "travel"]),
        ("ReflectFold 5-in-1 Collapsible Disc", "OptiFrame", 34.0, "Lightweight 80cm diffuser and reflector bouncing soft natural portrait fill light.", ["reflector", "portrait", "lighting"]),
    ],
    "running-footwear": [
        ("StrideAero Carbon Road Runner", "StrideLab", 169.0, "Responsive nitrogen-foam marathon shoe with full-length carbon plate and breathable mesh.", ["running", "shoes", "carbon"]),
        ("StrideTrail Grip All-Terrain Shoe", "StrideLab", 139.0, "Protective rock-plate trail runner featuring 4mm Vibram lugs for muddy climbs.", ["trail", "shoes", "outdoor"]),
        ("CloudTempo Daily Trainer Shoe", "StrideLab", 119.0, "Balanced neutral cushioned sneaker built for high-mileage comfort and recovery runs.", ["running", "trainer", "cushion"]),
        ("MerinoRun Crew Socks (3-Pack)", "StrideLab", 38.0, "Blister-free temperature-regulating merino wool socks with targeted arch support.", ["socks", "merino", "running"]),
        ("NoShow Anti-Blister Running Socks (3-Pack)", "StrideLab", 29.0, "Lightweight tab-back cushioned socks engineered for fast summer tempo sessions.", ["socks", "running", "breathable"]),
        ("PaceBelt Bounce-Free Running Waist Pack", "PeakGear", 27.0, "Expandable zip belt securing phone, keys, and nutrition gels with reflective trim.", ["belt", "running", "storage"]),
        ("UltraLight Packable Windbreaker Shell", "StrideLab", 94.0, "Water-repellent breathable running jacket folding cleanly into its own chest pocket.", ["jacket", "windbreaker", "running"]),
        ("AeroCap Perforated Performance Hat", "StrideLab", 28.0, "Featherweight moisture-wicking brim cap keeping sweat out of eyes on long runs.", ["hat", "cap", "running"]),
        ("GlideWarm Thermal Running Tights", "StrideLab", 79.0, "Brushed-interior winter tights featuring zippered ankle cuffs and phone stash pocket.", ["tights", "winter", "running"]),
        ("ArchSupport Performance Insoles", "StrideLab", 34.0, "Shock-absorbing dual-density replacement insoles improving stability and stride comfort.", ["insoles", "comfort", "shoes"]),
        ("CedarDry Shoe Deodorizer Bags", "PeakGear", 18.0, "Activated bamboo charcoal inserts absorbing sweat and odor after workouts.", ["shoe-care", "accessory", "fresh"]),
        ("NightBeam Reflective Vest LED", "PeakGear", 32.0, "USB-rechargeable high-visibility chest lamp and strap keeping dusk runners visible.", ["safety", "led", "night-run"]),
        ("QuickLace Elastic No-Tie Laces", "StrideLab", 14.0, "Stretch-lock silicone-tipped laces designed for triathlons and snug fit.", ["laces", "shoes", "accessory"]),
        ("PaceShort 5-inch Liner Shorts", "StrideLab", 58.0, "Four-way stretch split shorts with supportive liner and rear bounce-proof zip pocket.", ["shorts", "running", "apparel"]),
        ("DryStep Waterproof Trail Gaiters", "PeakGear", 26.0, "Low-cut breathable ankle gaiters sealing debris and gravel out of trail shoes.", ["gaiters", "trail", "outdoor"]),
    ],
    "kitchen-coffee": [
        ("BrewGoose Electric Pour-Over Kettle", "BrewCraft", 129.0, "Precision 0.9L matte gooseneck kettle with PID degree control and hold timer.", ["kettle", "pour-over", "coffee"]),
        ("GrindCore Conical Burr Coffee Grinder", "BrewCraft", 149.0, "40-step stainless steel burr grinder yielding uniform grounds from espresso to cold brew.", ["grinder", "burr", "coffee"]),
        ("ClearDrip Borosilicate Pour-Over Carafe", "BrewCraft", 48.0, "Double-walled glass dripper and 600ml server brewed with thermal stability.", ["pour-over", "glass", "coffee"]),
        ("PureFilter Unbleached Paper Filters (100-Pack)", "BrewCraft", 14.0, "Oxygen-cleansed cone filters fitting standard 02 pour-over drippers cleanly.", ["filters", "coffee", "consumable"]),
        ("ExactGram Digital Coffee Scale Timer", "BrewCraft", 42.0, "0.1g precision waterproof scale with auto-tare and integrated brew stopwatch.", ["scale", "coffee", "timer"]),
        ("BaristaPro Milk Frothing Pitcher 450ml", "BrewCraft", 26.0, "Heavy-gauge stainless steel jug with precision spout for smooth latte art.", ["pitcher", "espresso", "latte"]),
        ("KeepWarm Vacuum Ceramic Travel Mug", "NomadPack", 32.0, "Ceramic-lined leakproof tumbler preserving pure coffee flavor without metallic taste.", ["mug", "travel", "coffee"]),
        ("ColdBrew Glass Immersion Maker 1L", "BrewCraft", 39.0, "Fine-mesh stainless filter carafe producing smooth concentrate overnight in the fridge.", ["cold-brew", "coffee", "glass"]),
        ("VaultBean Airtight Coffee Canister", "BrewCraft", 34.0, "One-way CO2 valve matte canister keeping roasted beans fresh for weeks.", ["canister", "storage", "coffee"]),
        ("BrewPress Insulated French Press 800ml", "BrewCraft", 64.0, "Double-wall stainless steel plunger locking in heat without risking glass cracks.", ["french-press", "coffee", "insulated"]),
        ("CrispSlice Japanese Chef Knife 8-inch", "BrewCraft", 119.0, "High-carbon stainless blade balanced with pakkawood handle for effortless prep.", ["knife", "kitchen", "cooking"]),
        ("EndGrain Walnut Cutting Board", "BrewCraft", 68.0, "Reversible oiled walnut chopping block with juice groove and finger grips.", ["cutting-board", "wood", "kitchen"]),
        ("TempTip Instant-Read Meat Thermometer", "BrewCraft", 28.0, "Waterproof 2-second digital folding probe with backlit rotating display.", ["thermometer", "cooking", "kitchen"]),
        ("CleanBrushes Grinder & Espresso Kit", "BrewCraft", 18.0, "Natural boar-bristle brush set and pick keeping burrs and group heads spotless.", ["cleaning", "coffee", "maintenance"]),
        ("DoubleGlass Espresso Cup Set (2)", "BrewCraft", 29.0, "Hand-blown insulated demitasse glasses suspending espresso visually while staying cool.", ["cups", "espresso", "glass"]),
    ],
    "travel-everyday-carry": [
        ("NomadPack Transit 28L Carry-On Backpack", "NomadPack", 179.0, "Clamshell weatherproof backpack with suspended 16-inch laptop bay and luggage pass-through.", ["backpack", "travel", "carry-on"]),
        ("NomadPack Everyday Tech Pouch", "NomadPack", 44.0, "Origami-style organizer tidying chargers, dongles, SSDs, and cables neatly.", ["pouch", "organizer", "tech"]),
        ("CompressCube Packing Cubes (3-Piece Set)", "NomadPack", 49.0, "Ultralight ripstop compression cubes maximizing suitcase and backpack space.", ["packing-cubes", "travel", "organizer"]),
        ("PassportVault RFID Travel Wallet", "NomadPack", 39.0, "Slim weather-sealed leather folio holding passport, boarding passes, and 6 cards.", ["wallet", "rfid", "travel"]),
        ("SlingLite Compact 3L Crossbody", "NomadPack", 59.0, "Minimalist daily sling with hidden anti-theft rear pocket and quick magnetic buckle.", ["sling", "edc", "bag"]),
        ("AeroRest Memory Foam Neck Pillow", "NomadPack", 34.0, "Ergonomic chin-support travel pillow compressing to half size in washable bag.", ["pillow", "flight", "comfort"]),
        ("ToiletryZip Hanging Wash Bag", "NomadPack", 38.0, "Leak-resistant TPU compartments and metal hook built for compact hotel sinks.", ["toiletry", "travel", "organizer"]),
        ("UniPlug 140W World Travel Adapter", "AeroTech", 54.0, "Retractable EU/UK/US/AU prongs with dual USB-C PD ports and surge protection.", ["adapter", "travel", "charger"]),
        ("TagFind Smart Luggage Tracker Card", "AeroTech", 32.0, "Ultra-thin rechargeable tracker card fitting cleanly in passports and wallets.", ["tracker", "luggage", "safety"]),
        ("FoldTote Packable Grocery Bag 20L", "NomadPack", 22.0, "Featherweight ripstop tote stuffing into an integrated palm-sized pouch.", ["tote", "packable", "eco"]),
        ("SteelSip Wide-Mouth Bottle 1L", "NomadPack", 38.0, "Powder-coated vacuum bottle with chug lid fitting car and backpack side pockets.", ["bottle", "travel", "insulated"]),
        ("StormShield Backpack Rain Cover", "NomadPack", 24.0, "Elastic seam-taped waterproof shell fitting 20L-35L commuting backpacks.", ["rain-cover", "backpack", "weather"]),
        ("KeyLoop Titanium EDC Carabiner", "PeakGear", 29.0, "Minimalist CNC titanium key clip with integrated bottle opener and gate spring.", ["edc", "keychain", "titanium"]),
        ("SleepMask Contoured Blackout 3D", "NomadPack", 22.0, "Zero-eye-pressure silk-blend flight mask blocking cabin glare completely.", ["sleep-mask", "flight", "comfort"]),
        ("LuggageScale Digital Hanging Strap", "NomadPack", 19.0, "Compact backlit 50kg suitcase scale preventing surprise airport baggage fees.", ["scale", "luggage", "travel"]),
    ],
}

# Co-purchase bundles used in deterministic demo orders so FBT produces real lift/confidence!
BUNDLES: List[List[str]] = [
    ["QuietWave Pro ANC Over-Ear Headphones", "HardShell Headphone Travel Case", "Silencio Replacement Ear Pads (Pair)"],
    ["NordicBook 14 Ultrabook 16GB/512GB", "ThunderHub 11-in-1 USB-C Dock", "WoolFelt 14-inch Laptop Sleeve", "GlidePrecision Wireless Ergonomic Mouse"],
    ["KeyMatrix 75% Hot-Swap Mechanical Keyboard", "DeskMat Merino Wool Extended Pad", "Coiled Aviator Keyboard Cable"],
    ["LumenGlow Matter Smart LED Bulb (4-Pack)", "HomeCore Thread Smart Hub", "DimTouch Wireless Wall Scene Switch"],
    ["PulseWatch 2 GPS Multisport Smartwatch", "Silicone Sport Watch Band 22mm", "PulseDock Magnetic Watch Fast Charger"],
    ["OptiPod Carbon Fiber Travel Tripod", "KeyLight Bi-Color LED Video Panel", "ClipMic Dual Wireless Lavalier System"],
    ["StrideAero Carbon Road Runner", "MerinoRun Crew Socks (3-Pack)", "PaceBelt Bounce-Free Running Waist Pack"],
    ["BrewGoose Electric Pour-Over Kettle", "GrindCore Conical Burr Coffee Grinder", "ExactGram Digital Coffee Scale Timer", "PureFilter Unbleached Paper Filters (100-Pack)"],
    ["NomadPack Transit 28L Carry-On Backpack", "NomadPack Everyday Tech Pouch", "CompressCube Packing Cubes (3-Piece Set)", "UniPlug 140W World Travel Adapter"],
]


def _seed_roles_and_users(db: Session) -> Tuple[User, List[User]]:
    for rname, desc in (("admin", "Platform administrator"), ("customer", "Storefront shopper")):
        if db.query(Role).filter(Role.name == rname).first() is None:
            db.add(Role(name=rname, description=desc))
    db.commit()

    admin_role = db.query(Role).filter(Role.name == "admin").first()
    cust_role = db.query(Role).filter(Role.name == "customer").first()

    admin_email = os.getenv("SEED_ADMIN_EMAIL", "admin@ecomrecosys.com").lower()
    admin_password = os.getenv("SEED_ADMIN_PASSWORD", "AdminDemo!2026")
    admin_user = db.query(User).filter(User.email == admin_email).first()
    if admin_user is None:
        admin_user = User(
            email=admin_email,
            full_name="Platform Admin",
            password_hash=hash_password(admin_password),
            role_id=admin_role.id,
            is_active=True,
        )
        db.add(admin_user)
        db.flush()
        db.add(UserPreference(user_id=admin_user.id))
        db.add(Cart(user_id=admin_user.id))
        db.add(Wishlist(user_id=admin_user.id))

    demo_email = os.getenv("SEED_DEMO_USER_EMAIL", "demo@ecomrecosys.com").lower()
    demo_password = os.getenv("SEED_DEMO_USER_PASSWORD", "DemoShopper!2026")
    demo_user = db.query(User).filter(User.email == demo_email).first()
    if demo_user is None:
        demo_user = User(
            email=demo_email,
            full_name="Avery Demo Shopper",
            password_hash=hash_password(demo_password),
            role_id=cust_role.id,
            is_active=True,
        )
        db.add(demo_user)
        db.flush()
        db.add(
            UserPreference(
                user_id=demo_user.id,
                preferred_categories=["audio-headphones", "laptops-computing", "kitchen-coffee"],
                preferred_brands=["soundforge", "nordicbyte"],
                price_sensitivity="medium",
            )
        )
        db.add(Cart(user_id=demo_user.id))
        db.add(Wishlist(user_id=demo_user.id))

    personas = [
        ("maya.lin@ecomrecosys.com", "Maya Lin", ["audio-headphones", "laptops-computing"]),
        ("daniel.okafor@ecomrecosys.com", "Daniel Okafor", ["running-footwear", "wearables-fitness"]),
        ("sofia.reyes@ecomrecosys.com", "Sofia Reyes", ["kitchen-coffee", "smart-home"]),
        ("liam.chen@ecomrecosys.com", "Liam Chen", ["photography-video", "travel-everyday-carry"]),
        ("arjun.mehta@ecomrecosys.com", "Arjun Mehta", ["laptops-computing", "smart-home"]),
        ("chloe.dubois@ecomrecosys.com", "Chloe Dubois", ["travel-everyday-carry", "audio-headphones"]),
        ("noah.patel@ecomrecosys.com", "Noah Patel", ["wearables-fitness", "running-footwear"]),
        ("hana.sato@ecomrecosys.com", "Hana Sato", ["kitchen-coffee", "photography-video"]),
        ("oliver.grant@ecomrecosys.com", "Oliver Grant", ["smart-home", "laptops-computing"]),
        ("zara.ali@ecomrecosys.com", "Zara Ali", ["audio-headphones", "wearables-fitness"]),
        ("ethan.brooks@ecomrecosys.com", "Ethan Brooks", ["travel-everyday-carry", "kitchen-coffee"]),
        ("priya.nair@ecomrecosys.com", "Priya Nair", ["running-footwear", "travel-everyday-carry"]),
        ("lucas.silva@ecomrecosys.com", "Lucas Silva", ["photography-video", "laptops-computing"]),
        ("emma.novak@ecomrecosys.com", "Emma Novak", ["smart-home", "kitchen-coffee"]),
        ("mateo.cruz@ecomrecosys.com", "Mateo Cruz", ["audio-headphones", "travel-everyday-carry"]),
        ("nina.kim@ecomrecosys.com", "Nina Kim", ["wearables-fitness", "smart-home"]),
    ]
    customers: List[User] = [demo_user]
    for email, name, cats in personas:
        u = db.query(User).filter(User.email == email).first()
        if u is None:
            u = User(
                email=email,
                full_name=name,
                password_hash=hash_password("ShopperDemo!2026"),
                role_id=cust_role.id,
                is_active=True,
            )
            db.add(u)
            db.flush()
            db.add(UserPreference(user_id=u.id, preferred_categories=cats))
            db.add(Cart(user_id=u.id))
            db.add(Wishlist(user_id=u.id))
        customers.append(u)

    db.commit()
    return admin_user, customers


def _seed_catalog(db: Session, rng: random.Random) -> Tuple[Dict[str, Product], Dict[str, List[Product]]]:
    cat_map: Dict[str, Category] = {}
    for name, slug, desc in CATEGORIES:
        c = db.query(Category).filter(Category.slug == slug).first()
        if c is None:
            c = Category(name=name, slug=slug, description=desc, is_active=True)
            db.add(c)
            db.flush()
        cat_map[slug] = c

    brand_map: Dict[str, Brand] = {}
    for name, slug, featured in BRANDS:
        b = db.query(Brand).filter(Brand.slug == slug).first()
        if b is None:
            b = Brand(name=name, slug=slug, description=f"{name} official catalog collection", is_featured=featured)
            db.add(b)
            db.flush()
        brand_map[name] = b
    db.commit()

    products_by_title: Dict[str, Product] = {}
    products_by_cat: Dict[str, List[Product]] = {slug: [] for _, slug, _ in CATEGORIES}
    sku_idx = 1001
    now = datetime.now(timezone.utc)

    for cat_slug, items in CATALOG_TEMPLATES.items():
        cat = cat_map[cat_slug]
        for title, brand_name, price, desc, tags in items:
            brand = brand_map[brand_name]
            existing = db.query(Product).filter(Product.title == title).first()
            if existing is None:
                discount = rng.choice([0, 0, 0, 5, 10, 12, 15, 20])
                rating = round(rng.uniform(4.0, 4.9), 1)
                reviews = rng.randint(18, 420)
                stock = rng.randint(8, 120)
                created_at = now - timedelta(days=rng.randint(2, 140))
                sku = f"ERS-{sku_idx}"
                prod = Product(
                    sku=sku,
                    slug=f"{slugify(title)}-{sku.lower()}",
                    title=title,
                    description=desc,
                    price=price,
                    discount_percent=float(discount),
                    rating=rating,
                    review_count=reviews,
                    stock_quantity=stock,
                    category_id=cat.id,
                    brand_id=brand.id,
                    attributes={
                        "warranty": rng.choice(["1 Year", "2 Years"]),
                        "material": rng.choice(["Anodized Aluminum", "Recycled Poly", "Stainless Steel", "Soft-Touch Matte"]),
                        "color": rng.choice(["Obsidian Black", "Slate Gray", "Warm Sand", "Arctic White", "Deep Forest"]),
                    },
                    tags=tags,
                    is_active=True,
                    created_at=created_at,
                )
                db.add(prod)
                db.flush()
                db.add(
                    ProductImage(
                        product_id=prod.id,
                        image_url=f"/images/products/{cat_slug}.svg",
                        alt_text=title,
                        is_primary=True,
                        sort_order=0,
                    )
                )
                existing = prod
            sku_idx += 1
            products_by_title[title] = existing
            products_by_cat[cat_slug].append(existing)

    db.commit()
    return products_by_title, products_by_cat


def _seed_interactions_and_orders(
    db: Session,
    customers: List[User],
    products_by_title: Dict[str, Product],
    products_by_cat: Dict[str, List[Product]],
    rng: random.Random,
) -> None:
    if db.query(UserEvent).count() > 0 or db.query(Order).count() > 0:
        return

    now = datetime.now(timezone.utc)
    all_products = list(products_by_title.values())

    # Deterministic bundle orders so Frequently Bought Together has strong real support/confidence/lift
    order_seq = 1
    for bundle in BUNDLES:
        bundle_prods = [products_by_title[t] for t in bundle if t in products_by_title]
        # Each bundle ordered by 4 distinct shoppers across the last 28 days
        buyers = rng.sample(customers, k=min(4, len(customers)))
        for buyer in buyers:
            ts = now - timedelta(days=rng.randint(1, 28), hours=rng.randint(0, 23))
            chosen = bundle_prods if rng.random() > 0.2 else bundle_prods[: max(2, len(bundle_prods) - 1)]
            subtotal = 0.0
            total = 0.0
            items: List[OrderItem] = []
            for p in chosen:
                qty = 1
                line_total = round(p.final_price * qty, 2)
                subtotal += p.price * qty
                total += line_total
                items.append(
                    OrderItem(
                        product_id=p.id,
                        quantity=qty,
                        unit_price=p.price,
                        discount_percent=p.discount_percent,
                        line_total=line_total,
                    )
                )
                # Preceding funnel events for chronological offline evaluation
                db.add(
                    UserEvent(
                        event_id=f"seed-view-{order_seq}-{p.id}",
                        user_id=buyer.id,
                        session_id=f"seed-sess-{buyer.id}-{order_seq}",
                        event_type="product_view",
                        product_id=p.id,
                        metadata_json={"source": "seed"},
                        created_at=ts - timedelta(minutes=25),
                    )
                )
                db.add(
                    UserEvent(
                        event_id=f"seed-cart-{order_seq}-{p.id}",
                        user_id=buyer.id,
                        session_id=f"seed-sess-{buyer.id}-{order_seq}",
                        event_type="add_to_cart",
                        product_id=p.id,
                        metadata_json={"source": "seed"},
                        created_at=ts - timedelta(minutes=10),
                    )
                )
                db.add(
                    UserEvent(
                        event_id=f"seed-buy-{order_seq}-{p.id}",
                        user_id=buyer.id,
                        session_id=f"seed-sess-{buyer.id}-{order_seq}",
                        event_type="purchase",
                        product_id=p.id,
                        metadata_json={"order_number": f"SEED-{order_seq:04d}"},
                        created_at=ts,
                    )
                )

            order = Order(
                order_number=f"SEED-{order_seq:04d}",
                user_id=buyer.id,
                subtotal=round(subtotal, 2),
                discount_total=round(max(0.0, subtotal - total), 2),
                total_amount=round(total, 2),
                status="delivered" if (now - ts).days > 7 else "confirmed",
                is_demo=True,
                shipping_address="100 Demo Commerce Way, Sample District",
                created_at=ts,
                items=items,
            )
            db.add(order)
            order_seq += 1

    # Additional browsing/click/wishlist events tailored to each user's preferred categories
    ev_seq = 1
    for cust in customers:
        pref = db.query(UserPreference).filter(UserPreference.user_id == cust.id).first()
        pref_cats = pref.preferred_categories if pref and pref.preferred_categories else ["audio-headphones"]
        pool: List[Product] = []
        for cslug in pref_cats:
            pool.extend(products_by_cat.get(cslug, []))
        if not pool:
            pool = all_products

        for _ in range(18):
            prod = rng.choice(pool if rng.random() < 0.8 else all_products)
            age_hours = rng.randint(1, 24 * 35)
            ts = now - timedelta(hours=age_hours)
            ev_type = rng.choices(
                ["product_view", "product_click", "add_to_wishlist", "add_to_cart"],
                weights=[55, 25, 10, 10],
            )[0]
            db.add(
                UserEvent(
                    event_id=f"seed-ev-{cust.id}-{ev_seq}",
                    user_id=cust.id,
                    session_id=f"seed-browse-{cust.id}",
                    event_type=ev_type,
                    product_id=prod.id,
                    metadata_json={"source": "seed"},
                    created_at=ts,
                )
            )
            ev_seq += 1

    # Seed representative search logs for admin analytics
    sample_queries = [
        ("wireless headphones", "hybrid", 6),
        ("mechanical keyboard", "hybrid", 4),
        ("pour over kettle", "semantic", 5),
        ("running shoes", "hybrid", 7),
        ("smart lighting", "keyword", 5),
        ("carry on backpack", "hybrid", 4),
        ("usb c dock", "keyword", 3),
        ("travel tripod", "semantic", 4),
    ]
    for idx, (q, mode, cnt) in enumerate(sample_queries):
        for rep in range(rng.randint(2, 5)):
            db.add(
                SearchLog(
                    query=q,
                    mode=mode,
                    user_id=rng.choice(customers).id,
                    results_count=cnt,
                    latency_ms=round(rng.uniform(11.0, 42.0), 2),
                    filters_json={},
                    created_at=now - timedelta(days=rng.randint(0, 14), hours=idx + rep),
                )
            )

    db.commit()


def run_seed(skip_embeddings: bool | None = None) -> None:
    Base.metadata.create_all(bind=engine)
    rng = random.Random(RNG_SEED)
    should_skip = (
        skip_embeddings
        if skip_embeddings is not None
        else os.getenv("SEED_SKIP_EMBEDDINGS", "false").lower() in ("1", "true", "yes")
    )
    db = SessionLocal()
    try:
        get_or_create_reco_config(db)
        _admin, customers = _seed_roles_and_users(db)
        products_by_title, products_by_cat = _seed_catalog(db, rng)
        _seed_interactions_and_orders(db, customers, products_by_title, products_by_cat, rng)
        if should_skip:
            print(
                f"Seed complete: {len(products_by_title)} products, "
                f"{len(customers)} customers (embeddings skipped via SEED_SKIP_EMBEDDINGS)"
            )
            return
        embed_res = embedding_service.generate_for_products(db)
        print(
            f"Seed complete: {len(products_by_title)} products, "
            f"{len(customers)} customers, embeddings generated={embed_res['generated']}, "
            f"skipped={embed_res['skipped']}, status={embed_res.get('status')}, "
            f"active_model={embed_res['model_info']['active_model']} "
            f"(is_fallback={embed_res['model_info']['is_fallback']})"
        )
    finally:
        db.close()


if __name__ == "__main__":
    run_seed(skip_embeddings="--skip-embeddings" in sys.argv)
