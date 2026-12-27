
from contextlib import asynccontextmanager
from mcp_server.server import mcp, mcp_http_app

import hashlib
import secrets

from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    Restaurant, Dish, User, AuthToken, Cart, CartItem
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend API for Twiggy Genie",
    version="1.0.0",
    lifespan=lifespan
)

security = HTTPBearer(auto_error=False)


# ---------- Request schemas ----------

class SignupRequest(BaseModel):
    email: str
    password: str
    city: str
    diet: str = "veg"
    allergens: list[str] = []
    budget: float = 500


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalProfile(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: float = 500

class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = 1


# ---------- Security helpers ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        200000
    ).hex()

    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, original_hash = stored_hash.split("$")

        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            200000
        ).hex()

        return secrets.compare_digest(new_hash, original_hash)

    except ValueError:
        return False


def create_access_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    db.add(AuthToken(
        user_id=user.id,
        token_hash=token_hash
    ))

    db.commit()

    return token


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required"
        )

    token_hash = hashlib.sha256(
        credentials.credentials.encode()
    ).hexdigest()

    saved_token = db.query(AuthToken).filter(
        AuthToken.token_hash == token_hash
    ).first()

    if not saved_token:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    user = db.query(User).filter(
        User.id == saved_token.user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user


def create_user_cart(db: Session, user: User):
    cart = Cart(user_id=user.id)
    db.add(cart)
    db.commit()


# ---------- Health check ----------

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Commerce API",
        "status": "running"
    }


# ---------- Authentication ----------

@app.post("/auth/signup")
def signup(
    request: SignupRequest,
    db: Session = Depends(get_db)
):
    if request.diet not in ["veg", "jain", "eggetarian", "nonveg"]:
        raise HTTPException(400, "Invalid diet preference")

    if request.budget <= 0:
        raise HTTPException(400, "Budget must be positive")

    existing_user = db.query(User).filter(
        User.email == request.email
    ).first()

    if existing_user:
        raise HTTPException(409, "Email already registered")

    user = User(
        email=request.email,
        password_hash=hash_password(request.password),
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    create_user_cart(db, user)
    token = create_access_token(db, user)

    return {
        "message": "Signup successful",
        "token": token,
        "user_id": user.id
    }


@app.post("/auth/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(
        User.email == request.email
    ).first()

    if not user or not user.password_hash:
        raise HTTPException(401, "Invalid email or password")

    if not verify_password(request.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")

    token = create_access_token(db, user)

    return {
        "message": "Login successful",
        "token": token,
        "user_id": user.id
    }


@app.get("/auth/me")
def get_profile(
    current_user: User = Depends(get_current_user)
):
    return {
        "user_id": current_user.id,
        "email": current_user.email,
        "city": current_user.city,
        "diet": current_user.diet,
        "allergens": current_user.allergens,
        "budget": current_user.budget
    }


# ---------- Automated evaluation token ----------

@app.post("/api/eval/token")
def evaluation_token(
    profile: EvalProfile,
    db: Session = Depends(get_db)
):
    if profile.diet not in ["veg", "jain", "eggetarian", "nonveg"]:
        raise HTTPException(400, "Invalid diet preference")

    if profile.budget <= 0:
        raise HTTPException(400, "Budget must be positive")

    user = User(
        city=profile.city,
        diet=profile.diet,
        allergens=profile.allergens,
        budget=profile.budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    create_user_cart(db, user)
    token = create_access_token(db, user)

    return {"token": token}


# ---------- Restaurant search ----------

@app.get("/restaurants")
def search_restaurants(
    city: str | None = None,
    db: Session = Depends(get_db)
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(Restaurant.city.ilike(city))

    restaurants = query.all()

    return [
        {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "rating": r.rating,
            "is_open": r.is_open,
            "price_band": r.price_band
        }
        for r in restaurants
    ]


# ---------- Menu retrieval ----------

@app.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db)
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        raise HTTPException(404, "Restaurant not found")

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).all()

    return {
        "restaurant": restaurant.name,
        "restaurant_id": restaurant_id,
        "menu": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating
            }
            for d in dishes
        ]
    }

# ---------- Cart management ----------

@app.get("/cart")
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart:
        raise HTTPException(404, "Cart not found")

    items = db.query(CartItem, Dish).join(
        Dish, CartItem.dish_id == Dish.id
    ).filter(
        CartItem.cart_id == cart.id
    ).all()

    result = []
    total = 0

    for cart_item, dish in items:
        subtotal = dish.price * cart_item.quantity
        total += subtotal

        result.append({
            "dish_id": dish.id,
            "name": dish.name,
            "quantity": cart_item.quantity,
            "price": dish.price,
            "subtotal": subtotal
        })

    return {
        "user_id": current_user.id,
        "items": result,
        "total": round(total, 2)
    }


@app.post("/cart/items")
def add_to_cart(
    request: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.quantity < 1 or request.quantity > 20:
        raise HTTPException(400, "Quantity must be between 1 and 20")

    dish = db.query(Dish).filter(
        Dish.id == request.dish_id
    ).first()

    if not dish:
        raise HTTPException(404, "Dish not found")

    # Enforce dietary restrictions.
    if current_user.diet == "veg" and dish.veg_type != "veg":
        raise HTTPException(403, "Dish does not match vegetarian preference")

    if current_user.diet == "jain" and not dish.jain_friendly:
        raise HTTPException(403, "Dish is not Jain-friendly")

    if current_user.diet == "eggetarian" and dish.veg_type == "nonveg":
        raise HTTPException(403, "Dish does not match eggetarian preference")

    # Enforce allergen restrictions.
    restricted = {
        allergen.lower() for allergen in current_user.allergens
    }

    dish_allergens = {
        allergen.lower() for allergen in (dish.allergens or [])
    }

    conflicts = restricted.intersection(dish_allergens)

    if conflicts:
        raise HTTPException(
            403,
            f"Dish contains restricted allergens: {sorted(conflicts)}"
        )

    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart:
        cart = Cart(user_id=current_user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)

    cart_item = db.query(CartItem).filter(
        CartItem.cart_id == cart.id,
        CartItem.dish_id == dish.id
    ).first()

    if cart_item:
        cart_item.quantity += request.quantity
    else:
        db.add(CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=request.quantity
        ))

    db.commit()

    return {
        "message": "Item added to cart",
        "dish_id": dish.id,
        "quantity_added": request.quantity
    }


@app.delete("/cart/items/{dish_id}")
def remove_from_cart(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cart = db.query(Cart).filter(
        Cart.user_id == current_user.id
    ).first()

    if not cart:
        raise HTTPException(404, "Cart not found")

    item = db.query(CartItem).filter(
        CartItem.cart_id == cart.id,
        CartItem.dish_id == dish_id
    ).first()

    if not item:
        raise HTTPException(404, "Item not found in your cart")

    db.delete(item)
    db.commit()

    return {
        "message": "Item removed from cart",
        "dish_id": dish_id
    }


# --------------------------------------------------
# MCP SERVER INTEGRATION
# --------------------------------------------------


class ProfileUpdate(BaseModel):
    address: str | None = None
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: float | None = None


@app.patch("/auth/profile")
def update_profile(
    request: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if request.diet is not None:
        if request.diet not in [
            "veg", "nonveg", "jain", "eggetarian"
        ]:
            raise HTTPException(
                status_code=400,
                detail="Invalid dietary preference"
            )

        user.diet = request.diet

    if request.address is not None:
        user.address = request.address.strip()

    if request.city is not None:
        valid_cities = {
            "bengaluru": "Bengaluru",
            "mumbai": "Mumbai",
            "delhi": "Delhi",
            "hyderabad": "Hyderabad",
            "chennai": "Chennai",
            "pune": "Pune"
        }

        city = valid_cities.get(
            request.city.strip().lower()
        )

        if not city:
            raise HTTPException(
                status_code=400,
                detail="Unsupported city"
            )

        user.city = city

    if request.allergens is not None:
        user.allergens = [
            item.strip().lower()
            for item in request.allergens
            if item.strip()
        ]

    if request.budget is not None:
        if not 0 < request.budget <= 100000:
            raise HTTPException(
                status_code=400,
                detail="Invalid budget"
            )

        user.budget = request.budget

    from backend.models import Confirmation

    db.query(Confirmation).filter(
        Confirmation.user_id == user.id,
        Confirmation.used == False
    ).update(
        {"used": True},
        synchronize_session=False
    )

    db.commit()
    db.refresh(user)

    return {
        "user_id": user.id,
        "email": user.email,
        "address": user.address,
        "city": user.city,
        "diet": user.diet,
        "allergens": user.allergens,
        "budget": user.budget
    }

app.mount("/mcp", mcp_http_app)
