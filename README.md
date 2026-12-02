# Smart Warranty and Asset Management System

A web-based application built using Python, Flask, HTML, CSS, and SQLite to manage product warranties, maintenance schedules, vehicle documents, and purchase invoices in one centralized platform.

## 🚀 Project Overview

Managing product warranties, invoices, maintenance schedules, and important vehicle documents can be difficult when everything is stored separately.

The **Smart Warranty and Asset Management System** provides a centralized solution that helps users organize their assets, track warranty expiry dates, receive reminders, and manage important documents.

## ✨ Key Features

- **Warranty Management:** Add, edit, and manage product warranty details.
- **Expiry Tracking:** Monitor warranty status and upcoming expiry dates.
- **Invoice Management:** Upload and organize purchase invoices.
- **Maintenance Tracker:** Maintain records of product maintenance.
- **Vehicle Document Management:** Store and track important vehicle documents.
- **Notifications:** Receive reminders for upcoming warranty expirations and maintenance.
- **AI Assistant:** Get assistance through an AI-powered feature.
- **OCR Support:** Extract text from supported invoice images and documents.
- **User Authentication:** Login system to access the application.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend development |
| Flask | Web framework |
| HTML | Webpage structure |
| CSS | Styling |
| SQLite | Database management |
| OpenAI API | AI assistant |
| OCR / Tesseract | Text extraction |

## 📂 Project Structure

```text
Smart-Warranty-and-Asset-Management-System/
│
├── app.py
├── ocr_test.py
├── .gitignore
│
├── static/
│   └── style.css
│
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── add_warranty.html
│   ├── edit_warranty.html
│   ├── maintenance.html
│   ├── notifications.html
│   ├── vehicle_documents.html
│   ├── ai_assistant.html
│   └── ...
│
└── README.md
```

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/hrishiranjan77/Smart-Warranty-and-Asset-Management-System.git
```

### 2. Open the Project Folder

```bash
cd Smart-Warranty-and-Asset-Management-System
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate Virtual Environment

**Windows:**

```bash
venv\Scripts\activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure Environment Variables

Create a `.env` file in the project folder:

```env
OPENAI_API_KEY=your_openai_api_key
FLASK_SECRET_KEY=your_secret_key
```

Keep your API keys private. Never upload your `.env` file to GitHub.

### 7. Run the Application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000/
```

## 🔐 Security

- API keys are stored in environment variables.
- Sensitive configuration files are excluded using `.gitignore`.
- Private invoices and database files should not be committed to the public repository.

## 🎯 Future Improvements

- Cloud database integration.
- Email and SMS notifications.
- Mobile-friendly interface.
- Advanced AI-based document analysis.
- Improved dashboard and analytics.
- Deployment on a cloud platform.

## 👨‍💻 Developer

**Hrishi Ranjan**

GitHub: [@hrishiranjan77](https://github.com/hrishiranjan77)

## ⭐ Support

If you find this project useful, consider giving the repository a star!

---

*Smart Warranty and Asset Management System — Manage your warranties, assets, and important documents in one place.*
