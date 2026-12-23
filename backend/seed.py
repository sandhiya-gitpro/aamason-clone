import os
from dotenv import load_dotenv
from pymongo import MongoClient

# Load variables from backend/.env
load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("DB_NAME", "aamason")

SAMPLE_PRODUCTS = [
    {
        "title": "Wireless Bluetooth Headphones",
        "description": "Over-ear noise-cancelling headphones with 30-hour battery life and built-in mic.",
        "category": "Electronics",
        "price": 2499.00,
        "stock": 25,
        "image_url": "https://via.placeholder.com/300x300?text=Headphones",
    },
    {
        "title": "Mechanical Gaming Keyboard",
        "description": "RGB backlit wired keyboard with tactile blue switches and anti-ghosting keys.",
        "category": "Electronics",
        "price": 1899.00,
        "stock": 18,
        "image_url": "https://via.placeholder.com/300x300?text=Keyboard",
    },
    {
        "title": "Ergonomic Wireless Mouse",
        "description": "2.4GHz silent wireless mouse with adjustable DPI and contoured grip.",
        "category": "Electronics",
        "price": 699.00,
        "stock": 40,
        "image_url": "https://via.placeholder.com/300x300?text=Mouse",
    },
    {
        "title": "USB-C Fast Charging Cable (2m)",
        "description": "Braided nylon 60W fast charging and data sync cable for phones and tablets.",
        "category": "Accessories",
        "price": 299.00,
        "stock": 100,
        "image_url": "https://via.placeholder.com/300x300?text=USB-C+Cable",
    },
    {
        "title": "Classic Cotton T-Shirt",
        "description": "100% breathable combed cotton crew-neck t-shirt for everyday wear.",
        "category": "Clothing",
        "price": 499.00,
        "stock": 60,
        "image_url": "https://via.placeholder.com/300x300?text=T-Shirt",
    },
    {
        "title": "Slim Fit Denim Jeans",
        "description": "Stretchable mid-rise denim jeans with classic five-pocket styling.",
        "category": "Clothing",
        "price": 1499.00,
        "stock": 30,
        "image_url": "https://via.placeholder.com/300x300?text=Jeans",
    },
    {
        "title": "Lightweight Running Shoes",
        "description": "Breathable mesh running sneakers with cushioned EVA sole for comfort.",
        "category": "Footwear",
        "price": 1999.00,
        "stock": 22,
        "image_url": "https://via.placeholder.com/300x300?text=Running+Shoes",
    },
    {
        "title": "Stainless Steel Water Bottle (1L)",
        "description": "Double-wall insulated bottle that keeps drinks cold for 24 hours or hot for 12 hours.",
        "category": "Home & Kitchen",
        "price": 599.00,
        "stock": 50,
        "image_url": "https://via.placeholder.com/300x300?text=Water+Bottle",
    },
    {
        "title": "Ceramic Coffee Mug (350ml)",
        "description": "Dishwasher- and microwave-safe matte finish ceramic mug.",
        "category": "Home & Kitchen",
        "price": 249.00,
        "stock": 75,
        "image_url": "https://via.placeholder.com/300x300?text=Coffee+Mug",
    },
    {
        "title": "Laptop Backpack (15.6 inch)",
        "description": "Water-resistant backpack with padded laptop compartment and USB charging port.",
        "category": "Bags & Luggage",
        "price": 1299.00,
        "stock": 35,
        "image_url": "https://via.placeholder.com/300x300?text=Backpack",
    },
    {
        "title": "Clean Code: A Handbook of Agile Software Craftsmanship",
        "description": "Classic guide on writing readable, maintainable, and testable code.",
        "category": "Books",
        "price": 899.00,
        "stock": 15,
        "image_url": "https://via.placeholder.com/300x300?text=Clean+Code",
    },
    {
        "title": "LED Desk Lamp",
        "description": "Foldable eye-care study lamp with 3 color modes and touch dimmer.",
        "category": "Home & Kitchen",
        "price": 799.00,
        "stock": 28,
        "image_url": "https://via.placeholder.com/300x300?text=Desk+Lamp",
    },
]


def seed_products():
    client = MongoClient(MONGODB_URI)
    db = client[DB_NAME]
    products_collection = db["products"]

    # Clear existing products so re-running doesn't create duplicates
    deleted = products_collection.delete_many({})
    print(f"Cleared {deleted.deleted_count} existing products.")

    # Insert sample products
    result = products_collection.insert_many(SAMPLE_PRODUCTS)
    print(f"Inserted {len(result.inserted_ids)} sample products into '{DB_NAME}.products'.")

    client.close()


if __name__ == "__main__":
    seed_products()