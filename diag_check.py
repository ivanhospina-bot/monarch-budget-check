import os
import oathtool

s = os.environ["MONARCH_MFA_SECRET"]
print("secret_len:", len(s))
print("has_dquote:", '"' in s)
print("has_squote:", "'" in s)
print("has_space:", " " in s)
print("repr_first_last:", repr(s[:2]), repr(s[-2:]))
code = oathtool.generate_otp(s)
print("otp:", code, "len:", len(code))

email = os.environ["MONARCH_EMAIL"]
print("email_len:", len(email))
pw = os.environ["MONARCH_PASSWORD"]
print("pw_len:", len(pw))
print("pw_has_quote:", '"' in pw or "'" in pw)
