"""
Trip Scrapper — Location Index
Indexed countries → states/regions → major cities for guided search.
"""

from __future__ import annotations

LOCATIONS = {
    "🇺🇸 United States": {
        "California": ["Los Angeles", "San Francisco", "San Diego", "San Jose", "Sacramento", "Oakland", "Fresno", "Long Beach"],
        "New York": ["New York City", "Brooklyn", "Manhattan", "Queens", "Buffalo", "Albany", "Rochester"],
        "Texas": ["Houston", "Dallas", "Austin", "San Antonio", "Fort Worth", "El Paso", "Arlington"],
        "Florida": ["Miami", "Orlando", "Tampa", "Jacksonville", "Fort Lauderdale", "St. Petersburg"],
        "Illinois": ["Chicago", "Springfield", "Naperville", "Aurora", "Evanston"],
        "Georgia": ["Atlanta", "Savannah", "Augusta", "Columbus", "Marietta"],
        "Pennsylvania": ["Philadelphia", "Pittsburgh", "Allentown", "Harrisburg"],
        "Arizona": ["Phoenix", "Tucson", "Scottsdale", "Mesa", "Chandler"],
        "Washington": ["Seattle", "Tacoma", "Spokane", "Bellevue", "Redmond"],
        "Colorado": ["Denver", "Colorado Springs", "Boulder", "Aurora", "Fort Collins"],
        "Massachusetts": ["Boston", "Cambridge", "Worcester", "Springfield"],
        "Ohio": ["Columbus", "Cleveland", "Cincinnati", "Toledo"],
        "North Carolina": ["Charlotte", "Raleigh", "Durham", "Greensboro"],
        "New Jersey": ["Newark", "Jersey City", "Trenton", "Princeton"],
        "Virginia": ["Richmond", "Virginia Beach", "Arlington", "Norfolk"],
    },
    "🇬🇧 United Kingdom": {
        "England": ["London", "Manchester", "Birmingham", "Liverpool", "Leeds", "Bristol", "Sheffield", "Newcastle", "Nottingham", "Leicester"],
        "Scotland": ["Edinburgh", "Glasgow", "Aberdeen", "Dundee", "Inverness"],
        "Wales": ["Cardiff", "Swansea", "Newport", "Wrexham"],
        "Northern Ireland": ["Belfast", "Derry", "Lisburn", "Newry"],
    },
    "🇨🇦 Canada": {
        "Ontario": ["Toronto", "Ottawa", "Mississauga", "Hamilton", "London", "Brampton", "Markham"],
        "British Columbia": ["Vancouver", "Victoria", "Surrey", "Burnaby", "Richmond"],
        "Quebec": ["Montreal", "Quebec City", "Laval", "Gatineau", "Sherbrooke"],
        "Alberta": ["Calgary", "Edmonton", "Red Deer", "Lethbridge", "Banff"],
        "Manitoba": ["Winnipeg", "Brandon", "Steinbach"],
        "Saskatchewan": ["Saskatoon", "Regina"],
    },
    "🇦🇺 Australia": {
        "New South Wales": ["Sydney", "Newcastle", "Wollongong", "Central Coast", "Parramatta"],
        "Victoria": ["Melbourne", "Geelong", "Ballarat", "Bendigo"],
        "Queensland": ["Brisbane", "Gold Coast", "Cairns", "Townsville", "Sunshine Coast"],
        "Western Australia": ["Perth", "Fremantle", "Mandurah", "Bunbury"],
        "South Australia": ["Adelaide", "Mount Gambier", "Glenelg"],
        "ACT": ["Canberra"],
    },
    "🇮🇳 India": {
        "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Thane", "Nashik", "Navi Mumbai"],
        "Delhi NCR": ["New Delhi", "Noida", "Gurgaon", "Faridabad", "Ghaziabad"],
        "Karnataka": ["Bangalore", "Mysore", "Mangalore", "Hubli"],
        "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Salem"],
        "Telangana": ["Hyderabad", "Warangal", "Secunderabad"],
        "West Bengal": ["Kolkata", "Howrah", "Durgapur", "Siliguri"],
        "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot"],
        "Rajasthan": ["Jaipur", "Udaipur", "Jodhpur", "Kota"],
    },
    "🇦🇪 UAE": {
        "Dubai": ["Dubai Marina", "Downtown Dubai", "Deira", "Jumeirah", "Business Bay", "JBR", "DIFC"],
        "Abu Dhabi": ["Abu Dhabi City", "Al Ain", "Khalifa City", "Yas Island"],
        "Sharjah": ["Sharjah City", "Al Nahda", "Al Majaz"],
        "Ajman": ["Ajman City"],
        "Ras Al Khaimah": ["RAK City"],
    },
    "🇩🇪 Germany": {
        "Bavaria": ["Munich", "Nuremberg", "Augsburg", "Regensburg"],
        "Berlin": ["Berlin"],
        "North Rhine-Westphalia": ["Cologne", "Dusseldorf", "Dortmund", "Essen", "Bonn"],
        "Hamburg": ["Hamburg"],
        "Hesse": ["Frankfurt", "Wiesbaden", "Kassel", "Darmstadt"],
        "Baden-Württemberg": ["Stuttgart", "Heidelberg", "Karlsruhe", "Freiburg"],
        "Lower Saxony": ["Hannover", "Brunswick", "Oldenburg"],
    },
    "🇫🇷 France": {
        "Île-de-France": ["Paris", "Versailles", "Boulogne-Billancourt", "Saint-Denis"],
        "Provence-Alpes-Côte d'Azur": ["Marseille", "Nice", "Cannes", "Toulon", "Aix-en-Provence"],
        "Auvergne-Rhône-Alpes": ["Lyon", "Grenoble", "Saint-Étienne", "Annecy"],
        "Nouvelle-Aquitaine": ["Bordeaux", "Limoges", "Poitiers", "La Rochelle"],
        "Occitanie": ["Toulouse", "Montpellier", "Nîmes", "Perpignan"],
    },
    "🇪🇸 Spain": {
        "Community of Madrid": ["Madrid", "Alcalá de Henares", "Getafe"],
        "Catalonia": ["Barcelona", "Girona", "Tarragona", "Lleida"],
        "Andalusia": ["Seville", "Málaga", "Granada", "Córdoba", "Marbella"],
        "Valencia": ["Valencia", "Alicante", "Benidorm", "Elche"],
        "Basque Country": ["Bilbao", "San Sebastián", "Vitoria"],
        "Balearic Islands": ["Palma de Mallorca", "Ibiza"],
        "Canary Islands": ["Las Palmas", "Tenerife"],
    },
    "🇮🇹 Italy": {
        "Lombardy": ["Milan", "Bergamo", "Brescia", "Como"],
        "Lazio": ["Rome", "Latina", "Viterbo"],
        "Campania": ["Naples", "Salerno", "Amalfi"],
        "Tuscany": ["Florence", "Pisa", "Siena", "Lucca"],
        "Veneto": ["Venice", "Verona", "Padua", "Vicenza"],
        "Piedmont": ["Turin", "Novara", "Asti"],
        "Emilia-Romagna": ["Bologna", "Parma", "Modena", "Rimini"],
    },
    "🇳🇱 Netherlands": {
        "North Holland": ["Amsterdam", "Haarlem", "Hilversum", "Zaandam"],
        "South Holland": ["Rotterdam", "The Hague", "Leiden", "Delft", "Dordrecht"],
        "Utrecht": ["Utrecht", "Amersfoort"],
        "North Brabant": ["Eindhoven", "Tilburg", "Breda", "'s-Hertogenbosch"],
        "Gelderland": ["Arnhem", "Nijmegen", "Apeldoorn"],
        "Overijssel": ["Enschede", "Zwolle"],
    },
    "🇸🇬 Singapore": {
        "Central": ["Orchard", "Marina Bay", "Raffles Place", "Clarke Quay", "Chinatown", "Bugis"],
        "East": ["Changi", "Tampines", "Bedok", "Pasir Ris"],
        "West": ["Jurong", "Clementi", "Bukit Batok"],
        "North": ["Woodlands", "Yishun", "Sembawang"],
        "North-East": ["Sengkang", "Punggol", "Hougang", "Serangoon"],
    },
    "🇧🇷 Brazil": {
        "São Paulo": ["São Paulo City", "Campinas", "Santos", "Guarulhos"],
        "Rio de Janeiro": ["Rio de Janeiro City", "Niterói", "Petrópolis"],
        "Minas Gerais": ["Belo Horizonte", "Uberlândia", "Juiz de Fora"],
        "Bahia": ["Salvador", "Feira de Santana"],
        "Rio Grande do Sul": ["Porto Alegre", "Caxias do Sul", "Gramado"],
        "Paraná": ["Curitiba", "Londrina", "Foz do Iguaçu"],
    },
}

# Flat list of industries
INDUSTRIES = [
    ("🍽️", "Restaurants"),
    ("☕", "Cafes & Coffee Shops"),
    ("🏨", "Hotels & Lodging"),
    ("🔧", "Plumbers"),
    ("⚡", "Electricians"),
    ("🏗️", "Construction Companies"),
    ("🦷", "Dentists"),
    ("🏥", "Hospitals & Clinics"),
    ("💊", "Pharmacies"),
    ("💇", "Hair Salons & Barbers"),
    ("💅", "Spas & Beauty"),
    ("🏋️", "Gyms & Fitness"),
    ("🏫", "Schools & Tutoring"),
    ("🚗", "Car Dealerships"),
    ("🔧", "Auto Repair & Mechanics"),
    ("🏪", "Retail & Shops"),
    ("🛒", "Supermarkets & Groceries"),
    ("📱", "Phone & Electronics Repair"),
    ("👔", "Clothing & Fashion"),
    ("🏦", "Banks & Financial Services"),
    ("⚖️", "Law Firms & Lawyers"),
    ("📊", "Accounting & Tax"),
    ("🏠", "Real Estate Agencies"),
    ("🚚", "Logistics & Moving"),
    ("🎨", "Interior Design"),
    ("📸", "Photography Studios"),
    ("🖨️", "Printing Services"),
    ("💻", "IT Services & Tech"),
    ("🐾", "Veterinary & Pet Services"),
    ("🌱", "Landscaping & Gardening"),
    ("🧹", "Cleaning Services"),
    ("🔒", "Security Services"),
    ("✈️", "Travel Agencies"),
    ("🎉", "Event Planning"),
    ("🍕", "Fast Food & Takeaway"),
]


def get_countries() -> list[str]:
    return list(LOCATIONS.keys())


def get_states(country: str) -> list[str]:
    return list(LOCATIONS.get(country, {}).keys())


def get_cities(country: str, state: str) -> list[str]:
    return LOCATIONS.get(country, {}).get(state, [])


def get_industry_names() -> list[tuple[str, str]]:
    """Returns list of (emoji, name) tuples."""
    return INDUSTRIES


def build_search_query(industry: str, city: str, state: str, country: str) -> str:
    """Build the Google Maps search query from selections."""
    country_clean = country.split(" ", 1)[1] if " " in country else country
    return f"{industry} in {city}, {state}, {country_clean}"


def build_country_search_query(industry: str, country: str) -> str:
    """Build search query for entire country."""
    country_clean = country.split(" ", 1)[1] if " " in country else country
    return f"{industry} in {country_clean}"
