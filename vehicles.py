"""
vehicles.py - Suggestions for the "Make" and "Model" boxes on the claim form.

These are SUGGESTIONS only. The form still accepts any make or model the
person types, because no list can cover every car on the road.

The makes are brands commonly sold in Qatar. Add a make or model by editing
the dictionary below; the form picks it up automatically.
"""

VEHICLE_MODELS = {
    "Audi": ["A3", "A4", "A5", "A6", "A7", "A8", "e-tron GT", "Q3", "Q5", "Q7", "Q8"],
    "BMW": ["1 Series", "2 Series", "3 Series", "4 Series", "5 Series", "7 Series",
            "i4", "iX", "X1", "X3", "X5", "X6", "X7"],
    "Cadillac": ["CT4", "CT5", "Escalade", "XT4", "XT5", "XT6"],
    "Changan": ["Alsvin", "CS35 Plus", "CS75 Plus", "CS85", "CS95", "Eado", "UNI-K"],
    "Chery": ["Arrizo 6", "Tiggo 4 Pro", "Tiggo 7 Pro", "Tiggo 8 Pro"],
    "Chevrolet": ["Camaro", "Captiva", "Groove", "Malibu", "Silverado", "Spark",
                  "Suburban", "Tahoe", "Traverse"],
    "Dodge": ["Challenger", "Charger", "Durango"],
    "Ford": ["Bronco", "Edge", "Expedition", "Explorer", "F-150", "Mustang", "Ranger", "Territory"],
    "Geely": ["Coolray", "Emgrand", "Monjaro", "Okavango", "Tugella"],
    "Genesis": ["G70", "G80", "G90", "GV70", "GV80"],
    "GMC": ["Acadia", "Sierra", "Terrain", "Yukon"],
    "Honda": ["Accord", "City", "Civic", "CR-V", "HR-V", "Pilot"],
    "Hyundai": ["Accent", "Azera", "Creta", "Elantra", "Grand i10", "Kona", "Palisade",
                "Santa Fe", "Sonata", "Tucson"],
    "Infiniti": ["Q50", "QX50", "QX55", "QX60", "QX80"],
    "Isuzu": ["D-Max", "MU-X"],
    "Jeep": ["Cherokee", "Compass", "Gladiator", "Grand Cherokee", "Wrangler"],
    "Kia": ["Carnival", "Cerato", "K5", "Pegas", "Picanto", "Rio", "Seltos", "Sonet",
            "Sorento", "Sportage", "Telluride"],
    "Land Rover": ["Defender", "Discovery", "Discovery Sport", "Range Rover",
                   "Range Rover Evoque", "Range Rover Sport", "Range Rover Velar"],
    "Lexus": ["ES", "GX", "IS", "LS", "LX", "NX", "RX", "UX"],
    "Mazda": ["CX-3", "CX-30", "CX-5", "CX-9", "CX-90", "Mazda3", "Mazda6"],
    "Mercedes-Benz": ["A-Class", "C-Class", "CLA", "E-Class", "G-Class", "GLA", "GLC",
                      "GLE", "GLS", "S-Class"],
    "MG": ["GT", "HS", "MG3", "MG5", "MG6", "RX5", "RX8", "ZS"],
    "Mitsubishi": ["ASX", "Attrage", "Eclipse Cross", "L200", "Montero Sport", "Outlander",
                   "Pajero", "Xpander"],
    "Nissan": ["Altima", "Kicks", "Maxima", "Navara", "Pathfinder", "Patrol", "Sentra",
               "Sunny", "X-Terra", "X-Trail"],
    "Peugeot": ["208", "2008", "3008", "5008", "508", "Partner"],
    "Porsche": ["911", "Cayenne", "Macan", "Panamera", "Taycan"],
    "Renault": ["Captur", "Duster", "Koleos", "Megane", "Symbol"],
    "Skoda": ["Kamiq", "Karoq", "Kodiaq", "Octavia", "Superb"],
    "Subaru": ["Crosstrek", "Forester", "Impreza", "Outback", "WRX", "XV"],
    "Suzuki": ["Baleno", "Ciaz", "Dzire", "Ertiga", "Grand Vitara", "Jimny", "Swift", "Vitara"],
    "Tesla": ["Cybertruck", "Model 3", "Model S", "Model X", "Model Y"],
    "Toyota": ["Avalon", "Camry", "Coaster", "Corolla", "Corolla Cross", "Fortuner", "Hiace",
               "Hilux", "Land Cruiser", "Land Cruiser Prado", "Prius", "Raize", "RAV4",
               "Rush", "Sequoia", "Supra", "Tundra", "Yaris"],
    "Volkswagen": ["Golf", "ID.4", "Jetta", "Passat", "Polo", "T-Roc", "Teramont", "Tiguan",
                   "Touareg"],
    "Volvo": ["EX30", "S60", "S90", "XC40", "XC60", "XC90"],
}

# The makes in alphabetical order (ignoring capital letters), for the Make box.
VEHICLE_MAKES = sorted(VEHICLE_MODELS, key=str.lower)
