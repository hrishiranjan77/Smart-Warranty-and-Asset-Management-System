import os
import pytesseract
from PIL import Image, ImageOps, ImageEnhance

# Tesseract location
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# Image path
image_path = "uploads/test_invoice.png"

print("Checking image...")

if not os.path.exists(image_path):
    print("ERROR: Image not found!")
    print("Path:", image_path)
    exit()

print("Image found ✅")

# Open image
image = Image.open(image_path)

print("Image size:", image.size)
print("Image format:", image.format)

# Convert to grayscale
image = ImageOps.grayscale(image)

# Improve contrast
image = ImageEnhance.Contrast(image).enhance(2)

print("Running OCR...")

# OCR
text = pytesseract.image_to_string(
    image,
    config="--psm 6"
)

print("\n========== OCR RESULT ==========\n")
print(text)

print("\n========== END ==========")