"""Creates a small sample dataset in sample_data/."""
import os
from PIL import Image, ImageDraw

os.makedirs("sample_data", exist_ok=True)
for i in range(8):
    img = Image.new("RGB", (1920, 1080), (30 * i, 60, 200 - 20 * i))
    d = ImageDraw.Draw(img)
    for k in range(40):
        x, y = (k * 197 + i * 83) % 1800, (k * 131 + i * 47) % 960
        d.ellipse([x, y, x + 120, y + 120], outline=(255, 255, 255), width=6)
    img.save(f"sample_data/sample_{i}.png")
