"""python -m crewline.hashpw  ->  prints a value for CEO_PASSWORD_HASH"""
import getpass

from .auth import hash_password

if __name__ == "__main__":
    print(hash_password(getpass.getpass("New CEO password: ")))
