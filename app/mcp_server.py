from mcp.server.fastmcp import FastMCP
import json

mcp = FastMCP("raksha-disaster-mcp")

# Mock Database
INVENTORY_DB = {
    "rations": {
        "Leh Depot": "12,000 ready-to-eat MRE packages (Meals Ready-to-Eat)",
        "Srinagar Depot": "25,000 ready-to-eat MRE packages",
        "Jammu Depot": "50,000 ready-to-eat MRE packages",
    },
    "blankets": {
        "Leh Depot": "5,000 heavy woolen blankets",
        "Srinagar Depot": "10,000 heavy woolen blankets",
        "Jammu Depot": "20,000 heavy woolen blankets",
    },
    "medicine": {
        "Leh Depot": "800 advanced trauma care kits, 2,000 first-aid kits",
        "Srinagar Depot": "1,500 trauma care kits, 5,000 first-aid kits",
        "Jammu Depot": "3,000 trauma care kits, 10,000 first-aid kits",
    },
    "tents": {
        "Leh Depot": "300 weather-proof refugee/camp tents (capacities 10-12 persons)",
        "Srinagar Depot": "600 weather-proof camp tents",
        "Jammu Depot": "1,200 weather-proof camp tents",
    },
    "fuel": {
        "Leh Depot": "15,000 Liters of ATF (Aviation Turbine Fuel), 10,000 Liters Kerosene",
        "Srinagar Depot": "30,000 Liters ATF, 20,000 Liters Kerosene",
        "Jammu Depot": "60,000 Liters ATF, 40,000 Liters Kerosene",
    }
}

WEATHER_DB = {
    "ladakh": {
        "temperature": "-5°C to 12°C",
        "condition": "Heavy snow near passes, partially cloudy in Leh valley.",
        "avalanche_warning": "LEVEL 3 (High Risk) near Khardung La and Chang La.",
        "road_status": "NH-1D blocked near Zoji La due to fresh landslide. Cleaving operations underway by BRO."
    },
    "siachen": {
        "temperature": "-18°C to -10°C",
        "condition": "Severe blizzard conditions, wind speed up to 45 knots.",
        "avalanche_warning": "LEVEL 4 (Extreme Risk) across Siachen Glacier base and forward areas.",
        "road_status": "All tactical tracks closed due to heavy snow accumulation."
    },
    "srinagar": {
        "temperature": "8°C to 18°C",
        "condition": "Continuous heavy rainfall, risk of flash flooding in Jhelum basin.",
        "avalanche_warning": "LEVEL 1 (Low Risk) in plain areas, LEVEL 2 in higher reaches (Sonamarg).",
        "road_status": "Jammu-Srinagar National Highway (NH-44) open but slow-moving due to mudslides."
    },
    "uttarakhand": {
        "temperature": "12°C to 22°C",
        "condition": "Cloudburst warning in Kedarnath and Badrinath areas.",
        "avalanche_warning": "LEVEL 2 (Medium Risk) in high altitudes of Chamoli district.",
        "road_status": "Char Dham Yatra routes blocked at multiple locations due to shooting stones."
    }
}

ASSETS_DB = {
    "ladakh": {
        "helicopters": "4 x HAL Dhruv (Utility), 2 x CH-47 Chinook (Heavy Lift) standby at Leh Airbase",
        "rescue_squads": "3 x Army Search & Rescue columns (100 personnel total), 2 x NDRF teams in Leh",
        "boats": "Not deployed (high-altitude desert terrain)",
        "trucks": "15 x ALS 4x4 Army logistics trucks available"
    },
    "siachen": {
        "helicopters": "2 x HAL Cheetah (High altitude light utility) at Siachen base camp",
        "rescue_squads": "2 x specialized High Altitude Warfare School (HAWS) rescue squads",
        "boats": "Not deployed",
        "trucks": "Tactical snowmobiles only"
    },
    "srinagar": {
        "helicopters": "3 x Mi-17 V5 (Medium Lift) standby at Srinagar Airbase",
        "rescue_squads": "5 x Army Search & Rescue columns, 4 x NDRF battalions in Srinagar/Anantnag",
        "boats": "12 x inflatable motorized assault boats (Gemini boats) for river/flood rescue",
        "trucks": "30 x ALS 4x4 trucks and medical ambulances"
    },
    "uttarakhand": {
        "helicopters": "2 x HAL Dhruv, 1 x Mi-17 standby at Dehradun Airbase",
        "rescue_squads": "4 x Army columns, 3 x SDRF teams stationed near Rishikesh",
        "boats": "6 x motorized rescue boats standby at Rishikesh",
        "trucks": "20 x ALS 4x4 trucks"
    }
}

@mcp.tool()
def get_military_inventory(item_type: str) -> str:
    """Gets the available military inventory items (rations, blankets, medicine, tents, fuel) across depots.
    
    Args:
        item_type: The type of item to query (must be one of: rations, blankets, medicine, tents, fuel).
    """
    key = item_type.strip().lower()
    if key not in INVENTORY_DB:
        valid_keys = ", ".join(INVENTORY_DB.keys())
        return json.dumps({
            "status": "error",
            "message": f"Invalid item type '{item_type}'. Must be one of: {valid_keys}"
        })
    
    return json.dumps({
        "status": "success",
        "item_type": key,
        "inventory": INVENTORY_DB[key]
    })

@mcp.tool()
def get_weather_warning(region: str) -> str:
    """Queries current weather status, avalanche warnings, and road blocks for disaster-prone areas.
    
    Args:
        region: The target region (must be one of: ladakh, siachen, srinagar, uttarakhand).
    """
    key = region.strip().lower()
    if key not in WEATHER_DB:
        valid_keys = ", ".join(WEATHER_DB.keys())
        return json.dumps({
            "status": "error",
            "message": f"Region '{region}' not monitored. Monitored regions: {valid_keys}"
        })
        
    return json.dumps({
        "status": "success",
        "region": key,
        "weather_data": WEATHER_DB[key]
    })

@mcp.tool()
def get_rescue_assets(region: str) -> str:
    """Queries availability of Indian Army and NDRF rescue assets (helicopters, squads, boats) in a region.
    
    Args:
        region: The target region (must be one of: ladakh, siachen, srinagar, uttarakhand).
    """
    key = region.strip().lower()
    if key not in ASSETS_DB:
        valid_keys = ", ".join(ASSETS_DB.keys())
        return json.dumps({
            "status": "error",
            "message": f"Region '{region}' has no assets database. Available: {valid_keys}"
        })
        
    return json.dumps({
        "status": "success",
        "region": key,
        "assets_data": ASSETS_DB[key]
    })

if __name__ == "__main__":
    mcp.run("stdio")
