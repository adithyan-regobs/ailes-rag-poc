import enum
from sqlalchemy import Enum as SQLEnum

class UserRole(str, enum.Enum):
    ADMIN = "admin"
    CLIENT = "client"
    ADVISOR = "advisor"
    
    @classmethod
    def get_sa_type(cls):
        return SQLEnum(cls, name="user_role_enum")
