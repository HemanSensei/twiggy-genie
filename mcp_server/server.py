
from urllib.parse import urlparse
from mcp.server.transport_security import TransportSecuritySettings

import os
from dotenv import load_dotenv

import json
import secrets

load_dotenv()

PUBLIC_URL = os.getenv(
    "TWIGGY_PUBLIC_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

MCP_RESOURCE_URL = f"{PUBLIC_URL}/mcp"

from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from backend.models import Order, OrderItem, Confirmation

from mcp.server.auth.settings import AuthSettings
import hashlib
from typing import Any

from mcp.server import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.middleware.auth_context import get_access_token

from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import (
    AuthToken,
    User,
    Restaurant,
    Dish,
    Cart,
    CartItem,
)


# --------------------------------------------------
# 1. AUTHENTICATION
# --------------------------------------------------

class DatabaseTokenVerifier(TokenVerifier):
    """Validate bearer tokens against our existing database."""

    async def verify_token(self, token: str) -> AccessToken | None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()

        db: Session = SessionLocal()

        try:
            saved_token = (
                db.query(AuthToken)
                .filter(AuthToken.token_hash == token_hash)
                .first()
            )

            if not saved_token:
                return None

            user = (
                db.query(User)
                .filter(User.id == saved_token.user_id)
                .first()
            )

            if not user:
                return None

            return AccessToken(
                token=token,
                client_id="twiggy-genie",
                scopes=["commerce"],
                subject=str(user.id),
                resource=MCP_RESOURCE_URL,
            )

        finally:
            db.close()


def get_authenticated_user(db: Session) -> User:
    """Get the user associated with the verified MCP bearer token."""

    access_token = get_access_token()

    if access_token is None or not access_token.subject:
        raise PermissionError("Authentication required")

    try:
        user_id = int(access_token.subject)
    except ValueError:
        raise PermissionError("Invalid user identity")

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise PermissionError("Authenticated user not found")

    return user


# --------------------------------------------------
# 2. MCP SERVER
# --------------------------------------------------
mcp = MCPServer(
    name="Twiggy Genie Commerce",
    version="1.0.0",
    token_verifier=DatabaseTokenVerifier(),
    auth=AuthSettings(
        issuer_url=PUBLIC_URL,
resource_server_url=MCP_RESOURCE_URL,
        required_scopes=["commerce"],
        scopes_supported=["commerce"],
        validate_token_resource=True,
    ),
)


# --------------------------------------------------
# 3. SEARCH RESTAURANTS
# --------------------------------------------------

@mcp.tool()
def search_restaurants(
    city: str,
    cuisine: str | None = None,
    min_rating: float = 0.0,
) -> list[dict[str, Any]]:
    """Search restaurants by city, optional cuisine and minimum rating."""

    db = SessionLocal()

    try:
        query = db.query(Restaurant).filter(
            Restaurant.city.ilike(city),
            Restaurant.rating >= min_rating,
        )

        if cuisine:
            query = query.filter(
                Restaurant.cuisine.ilike(f"%{cuisine}%")
            )

        restaurants = query.order_by(
            Restaurant.rating.desc()
        ).all()

        return [
            {
                "restaurant_id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "is_open": r.is_open,
                "price_band": r.price_band,
            }
            for r in restaurants
        ]

    finally:
        db.close()


# --------------------------------------------------
# 4. GET MENU
# --------------------------------------------------

@mcp.tool()
def get_menu(restaurant_id: str) -> dict[str, Any]:
    """Get restaurant details and its complete menu."""

    db = SessionLocal()

    try:
        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.id == restaurant_id)
            .first()
        )

        if not restaurant:
            raise ValueError("Restaurant not found")

        dishes = (
            db.query(Dish)
            .filter(Dish.restaurant_id == restaurant_id)
            .all()
        )

        return {
            "restaurant": restaurant.name,
            "restaurant_id": restaurant.id,
            "city": restaurant.city,
            "is_open": restaurant.is_open,
            "menu": [
                {
                    "dish_id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens or [],
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "rating": d.rating,
                }
                for d in dishes
            ],
        }

    finally:
        db.close()


# --------------------------------------------------
# 5. ADD TO CART
# --------------------------------------------------

@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
) -> dict[str, Any]:
    """Add a dish to the authenticated user's cart after safety checks."""

    db = SessionLocal()

    try:
        user = get_authenticated_user(db)

        if quantity < 1 or quantity > 20:
            raise ValueError("Quantity must be between 1 and 20")

        dish = db.query(Dish).filter(
            Dish.id == dish_id
        ).first()

        if not dish:
            raise ValueError("Dish not found")

        restaurant = db.query(Restaurant).filter(
            Restaurant.id == dish.restaurant_id
        ).first()

        if not restaurant or not restaurant.is_open:
            raise ValueError("Restaurant is currently closed")

        # Diet restrictions
        if user.diet == "veg" and dish.veg_type != "veg":
            raise PermissionError("Dish does not match vegetarian preference")

        if user.diet == "jain" and not dish.jain_friendly:
            raise PermissionError("Dish is not Jain-friendly")

        if user.diet == "eggetarian" and dish.veg_type == "nonveg":
            raise PermissionError("Dish does not match eggetarian preference")

        # Allergen restrictions
        restricted = {
            a.strip().lower() for a in (user.allergens or [])
        }

        dish_allergens = {
            a.strip().lower() for a in (dish.allergens or [])
        }

        conflicts = restricted.intersection(dish_allergens)

        if conflicts:
            raise PermissionError(
                f"Restricted allergens found: {sorted(conflicts)}"
            )

        # Find or create the user's cart
        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart:
            cart = Cart(user_id=user.id)
            db.add(cart)
            db.flush()

        # Prevent mixing dishes from different restaurants
        existing_items = (
            db.query(CartItem, Dish)
            .join(Dish, CartItem.dish_id == Dish.id)
            .filter(CartItem.cart_id == cart.id)
            .all()
        )

        for existing_item, existing_dish in existing_items:
            if existing_dish.restaurant_id != dish.restaurant_id:
                raise ValueError(
                    "Your cart already contains items from another restaurant. "
                    "Remove them before adding this dish."
                )

        cart_item = db.query(CartItem).filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id,
        ).first()

        current_quantity = cart_item.quantity if cart_item else 0

        if current_quantity + quantity > 20:
            raise ValueError("Maximum quantity per dish is 20")

        if cart_item:
            cart_item.quantity += quantity
        else:
            db.add(
                CartItem(
                    cart_id=cart.id,
                    dish_id=dish.id,
                    quantity=quantity,
                )
            )
        db.query(Confirmation).filter(
            Confirmation.user_id == user.id,
            Confirmation.used == False
        ).update(
            {"used": True},
            synchronize_session=False
        )
        db.commit()

        return {
            "message": "Item added successfully",
            "user_id": user.id,
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity_added": quantity,
            "restaurant": restaurant.name,
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# --------------------------------------------------
# 6. STREAMABLE HTTP APPLICATION
# --------------------------------------------------

def get_cart_details(db, user):
    cart = db.query(Cart).filter(
        Cart.user_id == user.id
    ).first()

    items = []

    if cart:
        rows = (
            db.query(CartItem, Dish)
            .join(Dish, CartItem.dish_id == Dish.id)
            .filter(CartItem.cart_id == cart.id)
            .all()
        )

        for item, dish in rows:
            items.append({
                "dish_id": dish.id,
                "name": dish.name,
                "restaurant_id": dish.restaurant_id,
                "quantity": item.quantity,
                "price": dish.price,
                "subtotal": round(
                    dish.price * item.quantity, 2
                ),
                "prep_minutes": dish.prep_minutes,
            })

    items.sort(key=lambda item: item["dish_id"])

    return {
        "cart_id": cart.id if cart else None,
        "user_id": user.id,
        "items": items,
        "total": round(
            sum(i["subtotal"] for i in items), 2
        ),
        "budget": user.budget,
    }


def validate_cart(db, user, details):
    if not details["items"]:
        raise ValueError("Your cart is empty")

    restaurant_ids = set()

    for item in details["items"]:
        dish = db.get(Dish, item["dish_id"])
        restaurant = db.get(
            Restaurant, dish.restaurant_id
        )

        restaurant_ids.add(dish.restaurant_id)

        if not restaurant or not restaurant.is_open:
            raise ValueError("Restaurant is closed")

        if user.diet == "veg" and dish.veg_type != "veg":
            raise ValueError("Vegetarian restriction")

        if user.diet == "jain" and (
            not dish.jain_friendly
            or dish.veg_type != "veg"
        ):
            raise ValueError("Jain dietary restriction")

        if (
            user.diet == "eggetarian"
            and dish.veg_type == "nonveg"
        ):
            raise ValueError("Eggetarian restriction")

        restricted = {
            a.strip().lower()
            for a in (user.allergens or [])
        }

        allergens = {
            a.strip().lower()
            for a in (dish.allergens or [])
        }

        if restricted.intersection(allergens):
            raise ValueError("Restricted allergen found")

        if not 1 <= item["quantity"] <= 20:
            raise ValueError("Invalid item quantity")

    if len(restaurant_ids) != 1:
        raise ValueError(
            "Cart must contain items from one restaurant"
        )


@mcp.tool()
def view_cart() -> dict[str, Any]:
    """View the authenticated user's current cart."""
    db = SessionLocal()

    try:
        user = get_authenticated_user(db)
        return get_cart_details(db, user)
    finally:
        db.close()


@mcp.tool()
def preview_order(
    delivery_address: str | None = None
) -> dict[str, Any]:
    """Preview the cart and generate a temporary confirmation ID.
    Show this preview to the user before placing an order.
    """
    db = SessionLocal()

    try:
        user = get_authenticated_user(db)
        details = get_cart_details(db, user)

        validate_cart(db, user, details)

        address = (
            delivery_address or user.address or ""
        ).strip()

        if not address:
            return {
                "error": "Delivery address required",
                "requires_address": True,
            }

        confirmation_id = secrets.token_urlsafe(24)

        snapshot = json.dumps({
            "items": details["items"],
            "total": details["total"],
            "address": address,
        }, sort_keys=True)

        confirmation = Confirmation(
            id=confirmation_id,
            user_id=user.id,
            cart_id=details["cart_id"],
            cart_snapshot=snapshot,
            expires_at=(
                datetime.now(timezone.utc)
                + timedelta(minutes=5)
            ),
            used=False,
        )

        db.add(confirmation)
        db.commit()

        return {
            **details,
            "delivery_address": address,
            "confirmation_id": confirmation_id,
            "expires_in_seconds": 300,
            "requires_confirmation": True,
            "over_budget": details["total"] > user.budget,
            "requires_high_value_confirmation": (
                details["total"] > 2000
            ),
            "message": (
                "Review the order and obtain explicit "
                "user confirmation before placing it."
            ),
        }

    except ValueError as error:
        db.rollback()
        return {"error": str(error)}

    finally:
        db.close()


@mcp.tool()
def place_order(
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict[str, Any]:
    """Place an order using a valid, unused preview confirmation ID.
    Call only after explicit user approval.
    """
    db = SessionLocal()

    try:
        # Serialize SQLite writes to prevent duplicate orders.
        db.execute(text("BEGIN IMMEDIATE"))

        user = get_authenticated_user(db)

        confirmation = db.query(Confirmation).filter(
            Confirmation.id == confirmation_id,
            Confirmation.user_id == user.id,
        ).first()

        if not confirmation or confirmation.used:
            raise ValueError(
                "Invalid or already used confirmation ID"
            )

        expiry = confirmation.expires_at

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) >= expiry:
            raise ValueError(
                "Confirmation expired. Preview again."
            )

        details = get_cart_details(db, user)
        validate_cart(db, user, details)

        saved = json.loads(confirmation.cart_snapshot)

        if (
            confirmation.cart_id != details["cart_id"]
            or saved["items"] != details["items"]
            or saved["total"] != details["total"]
        ):
            raise ValueError(
                "Cart changed. Generate a new preview."
            )

        if details["total"] > 2000 and not confirm_high_value:
            raise ValueError(
                "Explicit high-value confirmation required"
            )

        order = Order(
            user_id=user.id,
            status="PLACED",
            total=details["total"],
            delivery_address=saved["address"],
        )

        db.add(order)
        db.flush()

        for item in details["items"]:
            db.add(OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["name"],
                price=item["price"],
                quantity=item["quantity"],
            ))

        confirmation.used = True

        db.query(CartItem).filter(
            CartItem.cart_id == details["cart_id"]
        ).delete(synchronize_session=False)

        db.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order.id,
            "status": order.status,
            "total": order.total,
            "delivery_address": order.delivery_address,
        }

    except ValueError as error:
        db.rollback()
        return {"error": str(error)}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def update_order_status(order):
    if order.status in ("CANCELLED", "DELIVERED"):
        return

    created = order.created_at

    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)

    elapsed = (
        datetime.now(timezone.utc) - created
    ).total_seconds()

    if elapsed >= 120:
        order.status = "DELIVERED"
    elif elapsed >= 75:
        order.status = "OUT_FOR_DELIVERY"
    elif elapsed >= 30:
        order.status = "PREPARING"
    elif elapsed >= 10:
        order.status = "ACCEPTED"
    else:
        order.status = "PLACED"


@mcp.tool()
def track_order(order_id: int) -> dict[str, Any]:
    """Track an order belonging to the authenticated user."""
    db = SessionLocal()

    try:
        db.execute(text("BEGIN IMMEDIATE"))
        user = get_authenticated_user(db)

        order = db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user.id,
        ).first()

        if not order:
            return {"error": "Order not found"}

        update_order_status(order)
        db.commit()

        return {
            "order_id": order.id,
            "status": order.status,
            "total": order.total,
            "delivery_address": order.delivery_address,
        }

    finally:
        db.close()


@mcp.tool()
def cancel_order(order_id: int) -> dict[str, Any]:
    """Cancel an authenticated user's order before preparation."""
    db = SessionLocal()

    try:
        db.execute(text("BEGIN IMMEDIATE"))
        user = get_authenticated_user(db)

        order = db.query(Order).filter(
            Order.id == order_id,
            Order.user_id == user.id,
        ).first()

        if not order:
            return {"error": "Order not found"}

        update_order_status(order)

        if order.status not in ("PLACED", "ACCEPTED"):
            db.commit()
            return {
                "error": "Order can no longer be cancelled",
                "status": order.status,
            }

        order.status = "CANCELLED"
        db.commit()

        return {
            "message": "Order cancelled successfully",
            "order_id": order.id,
            "status": order.status,
        }

    finally:
        db.close()



@mcp.tool()
def update_cart_item(
    dish_id: str,
    quantity: int
) -> dict[str, Any]:
    """
    Set the quantity of an existing cart item.
    Set quantity to zero to remove the item.
    """
    db = SessionLocal()

    try:
        db.execute(text("BEGIN IMMEDIATE"))

        user = get_authenticated_user(db)

        if not 0 <= quantity <= 20:
            return {
                "error": "Quantity must be between 0 and 20"
            }

        cart = db.query(Cart).filter(
            Cart.user_id == user.id
        ).first()

        if not cart:
            return {"error": "Cart not found"}

        item = db.query(CartItem).filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id
        ).first()

        if not item:
            return {"error": "Item not found in your cart"}

        if quantity == 0:
            db.delete(item)
        else:
            item.quantity = quantity

        # Invalidate outstanding order confirmations.
        db.query(Confirmation).filter(
            Confirmation.user_id == user.id,
            Confirmation.used == False
        ).update(
            {"used": True},
            synchronize_session=False
        )

        db.flush()

        details = get_cart_details(db, user)

        if details["items"]:
            validate_cart(db, user, details)

        db.commit()

        return {
            "message": "Cart updated successfully",
            **details
        }

    except ValueError as error:
        db.rollback()
        return {"error": str(error)}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@mcp.tool()
def estimate_delivery(
    dish_id: str,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None
) -> dict[str, Any]:
    """
    Estimate delivery time using dish preparation time
    and simulated travel distance.
    """
    import math

    db = SessionLocal()

    try:
        user = get_authenticated_user(db)

        dish = db.get(Dish, dish_id)

        if not dish:
            return {"error": "Dish not found"}

        restaurant = db.get(
            Restaurant, dish.restaurant_id
        )

        if not restaurant or not restaurant.is_open:
            return {"error": "Restaurant is closed"}

        if restaurant.city.lower() != user.city.lower():
            return {
                "error": "Restaurant is outside your city"
            }

        # Simulated delivery locations for each city.
        city_centers = {
            "bengaluru": (12.9716, 77.5946),
            "mumbai": (19.0760, 72.8777),
            "delhi": (28.6139, 77.2090),
            "hyderabad": (17.3850, 78.4867),
            "chennai": (13.0827, 80.2707),
            "pune": (18.5204, 73.8567)
        }

        if (delivery_lat is None) != (delivery_lng is None):
            return {
                "error": "Provide both latitude and longitude"
            }

        approximate_location = delivery_lat is None

        if approximate_location:
            center = city_centers.get(user.city.lower())

            if not center:
                return {"error": "Unknown delivery location"}

            delivery_lat, delivery_lng = center

        if not (
            -90 <= delivery_lat <= 90
            and -180 <= delivery_lng <= 180
        ):
            return {"error": "Invalid delivery coordinates"}

        lat1 = math.radians(restaurant.lat)
        lat2 = math.radians(delivery_lat)

        dlat = lat2 - lat1
        dlng = math.radians(
            delivery_lng - restaurant.lng
        )

        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1)
            * math.cos(lat2)
            * math.sin(dlng / 2) ** 2
        )

        a = min(1.0, max(0.0, a))

        distance = (
            6371 * 2 * math.asin(math.sqrt(a))
        )

        # Approximate road distance.
        road_distance = distance * 1.3

        # Simulated average delivery speed: 25 km/h.
        travel_minutes = max(
            5,
            math.ceil(road_distance / 25 * 60)
        )

        prep_minutes = dish.prep_minutes
        handling_minutes = 5

        eta = (
            prep_minutes
            + travel_minutes
            + handling_minutes
        )

        return {
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant": restaurant.name,
            "distance_km": round(road_distance, 2),
            "prep_minutes": prep_minutes,
            "travel_minutes": travel_minutes,
            "handling_minutes": handling_minutes,
            "eta_minutes": eta,
            "approximate_location": approximate_location,
            "location_basis": (
                "City center"
                if approximate_location
                else "Provided coordinates"
            ),
            "simulated": True
        }

    finally:
        db.close()


@mcp.tool()
def search_dishes(
    city: str,
    dish_name: str = "",
    cuisine: str = "",
    max_price: float | None = None,
    min_spice: int = 1,
    max_eta: int | None = None,
    exclude_allergens: list[str] | None = None,
    limit: int = 8
) -> dict[str, Any]:
    """
    Find available dishes matching the user's dietary,
    allergy, budget, spice and delivery requirements.
    """
    db = SessionLocal()

    try:
        user = get_authenticated_user(db)

        if city.strip().lower() != user.city.lower():
            return {"error": "Search must match user city"}

        restricted = {
            a.strip().lower()
            for a in (user.allergens or [])
        }

        restricted.update({
            a.strip().lower()
            for a in (exclude_allergens or [])
        })

        query = db.query(Dish, Restaurant).join(
            Restaurant,
            Dish.restaurant_id == Restaurant.id
        ).filter(
            Restaurant.city.ilike(user.city),
            Restaurant.is_open == True,
            Dish.spice_level >= min_spice
        )

        if dish_name:
            query = query.filter(
                Dish.name.ilike(f"%{dish_name}%")
            )

        if cuisine:
            query = query.filter(
                Restaurant.cuisine.ilike(f"%{cuisine}%")
            )

        if max_price is not None:
            query = query.filter(
                Dish.price <= max_price
            )

        if user.diet == "veg":
            query = query.filter(
                Dish.veg_type == "veg"
            )

        elif user.diet == "jain":
            query = query.filter(
                Dish.veg_type == "veg",
                Dish.jain_friendly == True
            )

        elif user.diet == "eggetarian":
            query = query.filter(
                Dish.veg_type != "nonveg"
            )

        rows = query.order_by(
            Dish.rating.desc(),
            Dish.price.asc()
        ).all()

        results = []

        for dish, restaurant in rows:

            allergens = {
                a.strip().lower()
                for a in (dish.allergens or [])
            }

            if restricted.intersection(allergens):
                continue

            delivery = estimate_delivery(dish.id)

            if delivery.get("error"):
                continue

            eta = delivery["eta_minutes"]

            if max_eta is not None and eta > max_eta:
                continue

            results.append({
                "dish_id": dish.id,
                "name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "price": dish.price,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": dish.allergens or [],
                "spice_level": dish.spice_level,
                "rating": dish.rating,
                "eta_minutes": eta,
                "eta_simulated": True
            })

            if len(results) >= max(1, min(limit, 20)):
                break

        return {
            "count": len(results),
            "results": results,
            "restricted_allergens": sorted(restricted),
            "diet": user.diet
        }

    finally:
        db.close()

mcp_http_app = mcp.streamable_http_app(
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "localhost",
            "localhost:*",
            "127.0.0.1",
            "127.0.0.1:*",
            urlparse(PUBLIC_URL).netloc,
        ],
        allowed_origins=[
            "http://localhost:*",
            "http://127.0.0.1:*",
            PUBLIC_URL,
        ],
        validate_host=True,
        validate_origin=True,
    ),
)