import requests

print("=== robots.txt ===")
r = requests.get("http://localhost:8000/robots.txt")
print(r.text)

print("=== catalogo pagina 1 ===")
r2 = requests.get("http://localhost:8000/catalogo/")
print(r2.text[:3000])
