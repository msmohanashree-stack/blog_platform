# Blog Platform with Comments

Built using Python Flask and SQLite.

## Features
- Register, login, logout; passwords are securely hashed
- Create, view, edit and delete blog posts
- Add and view comments
- Users can edit/delete only their own posts
- SQLite database is created automatically
- REST-style JSON endpoints for posts and comments
- Responsive pages

## Run in Windows PowerShell / VS Code terminal
```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## API routes
- GET /api/posts
- POST /api/posts (login required; JSON: title, content)
- GET /api/posts/<id>
- PUT /api/posts/<id> (owner login required)
- DELETE /api/posts/<id> (owner login required)
- GET /api/posts/<id>/comments
- POST /api/posts/<id>/comments (login required; JSON: content)

The `blog.db` file is created on first run. Change `app.secret_key` before any public deployment.
