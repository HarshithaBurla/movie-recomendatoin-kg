
import hashlib
import hmac
import os
import re
import uuid
from datetime import datetime, timezone

from neo4j.exceptions import ConstraintError

from src.graph.neo4j_connection import get_driver, NEO4J_DATABASE


# Password security configuration
HASH_ALGORITHM = "sha256"
HASH_ITERATIONS = 310000
SALT_SIZE = 32


def normalize_email(email):
    """Normalize an email address for consistent account lookup."""
    return email.strip().lower()


def validate_registration(name, email, password):
    """Validate registration details."""

    name = name.strip()
    email = normalize_email(email)

    if not name:
        return False, "Please enter your name."

    if len(name) > 100:
        return False, "Name must be 100 characters or fewer."

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return False, "Please enter a valid email address."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if len(password) > 128:
        return False, "Password must not exceed 128 characters."

    return True, "Validation successful."


def hash_password(password, salt=None):
    """Generate a salted PBKDF2 password hash."""

    if salt is None:
        salt = os.urandom(SALT_SIZE)

    password_hash = hashlib.pbkdf2_hmac(
        HASH_ALGORITHM,
        password.encode("utf-8"),
        salt,
        HASH_ITERATIONS,
    )

    return salt.hex(), password_hash.hex()


def verify_password(password, salt_hex, stored_hash, iterations):
    """Verify a password against its stored salted hash."""

    salt = bytes.fromhex(salt_hex)

    calculated_hash = hashlib.pbkdf2_hmac(
        HASH_ALGORITHM,
        password.encode("utf-8"),
        salt,
        iterations,
    ).hex()

    return hmac.compare_digest(calculated_hash, stored_hash)


def ensure_auth_schema():
    """Create the unique email constraint for User nodes."""

    driver = get_driver()

    try:
        with driver.session(database=NEO4J_DATABASE) as session:
            session.run("""
                CREATE CONSTRAINT user_email_unique IF NOT EXISTS
                FOR (u:User)
                REQUIRE u.email IS UNIQUE
            """).consume()
    finally:
        driver.close()


def register_user(name, email, password):
    """Register a new CineGraph user."""

    valid, message = validate_registration(name, email, password)

    if not valid:
        return False, message

    name = name.strip()
    email = normalize_email(email)

    try:
        ensure_auth_schema()

        salt, password_hash = hash_password(password)

        user_data = {
            "user_id": str(uuid.uuid4()),
            "name": name,
            "email": email,
            "password_hash": password_hash,
            "password_salt": salt,
            "iterations": HASH_ITERATIONS,
        }

        driver = get_driver()

        try:
            with driver.session(database=NEO4J_DATABASE) as session:
                session.run("""
                    CREATE (u:User {
                        userId: $user_id,
                        name: $name,
                        email: $email,
                        passwordHash: $password_hash,
                        passwordSalt: $password_salt,
                        passwordIterations: $iterations,
                        createdAt: datetime()
                    })
                """, **user_data).consume()

            return True, "Account created successfully."

        finally:
            driver.close()

    except ConstraintError:
        return False, "An account with this email already exists."

    except Exception:
        return False, "Registration failed. Please check the database connection."


def authenticate_user(email, password):
    """Authenticate a user and return safe profile information."""

    email = normalize_email(email)

    if not email or not password:
        return None, "Enter your email and password."

    driver = get_driver()

    try:
        with driver.session(database=NEO4J_DATABASE) as session:
            record = session.run("""
                MATCH (u:User {email: $email})
                RETURN u.userId AS userId,
                       u.name AS name,
                       u.email AS email,
                       u.passwordHash AS passwordHash,
                       u.passwordSalt AS passwordSalt,
                       u.passwordIterations AS iterations
            """, email=email).single()

        if record is None:
            return None, "Invalid email or password."

        user = record.data()

        if not verify_password(
            password,
            user["passwordSalt"],
            user["passwordHash"],
            user["iterations"],
        ):
            return None, "Invalid email or password."

        safe_user = {
            "userId": user["userId"],
            "name": user["name"],
            "email": user["email"],
        }

        return safe_user, "Login successful."

    except Exception:
        return None, "Login failed. Please check the database connection."

    finally:
        driver.close()
