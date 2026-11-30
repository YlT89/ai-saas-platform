from passlib.context import CryptContext


# 统一全站密码加密算法，兼容老数据
pwd_ctx = CryptContext(
    schemes=["bcrypt_sha256", "bcrypt", "pbkdf2_sha256"],
    deprecated="auto"
)

# 核心修复：在模块加载时，动态生成一个真实的、符合当前算法的假哈希
# 这样既防了时序攻击，又不会因为写死哈希导致算法不兼容报错
DUMMY_HASH = pwd_ctx.hash("dummy_password")

def get_password_hash(password: str) -> str:
    return pwd_ctx.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_ctx.verify(plain, hashed)