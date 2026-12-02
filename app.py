from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
from pathlib import Path

app = Flask(__name__)
app.secret_key = "replace-this-key-before-deployment"
DB = Path(__file__).with_name("blog.db")

def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS posts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          title TEXT NOT NULL, content TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS comments(
          id INTEGER PRIMARY KEY AUTOINCREMENT, post_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
          content TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
          FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
        """)

def require_login(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

@app.context_processor
def common():
    return {"current_username": session.get("username")}

@app.route("/")
def home():
    with connect() as con:
        posts = con.execute("""SELECT p.*, u.username,
          (SELECT COUNT(*) FROM comments c WHERE c.post_id=p.id) AS comment_count
          FROM posts p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC""").fetchall()
    return render_template("index.html", posts=posts)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username=request.form.get("username","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if not username or not email or len(password)<6:
            flash("Enter all details. Password must be at least 6 characters.")
        else:
            try:
                with connect() as con:
                    con.execute("INSERT INTO users(username,email,password) VALUES(?,?,?)",
                      (username,email,generate_password_hash(password)))
                flash("Registration successful. Please login.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Username or email already exists.")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        identity=request.form.get("identity","").strip()
        with connect() as con:
            user=con.execute("SELECT * FROM users WHERE username=? OR email=?",
                             (identity,identity.lower())).fetchone()
        if user and check_password_hash(user["password"],request.form.get("password","")):
            session.clear()
            session["user_id"],session["username"]=user["id"],user["username"]
            return redirect(url_for("home"))
        flash("Incorrect username/email or password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.")
    return redirect(url_for("home"))

@app.route("/post/new", methods=["GET","POST"])
@require_login
def new_post():
    if request.method=="POST":
        title=request.form.get("title","").strip()
        content=request.form.get("content","").strip()
        if title and content:
            with connect() as con:
                con.execute("INSERT INTO posts(user_id,title,content) VALUES(?,?,?)",
                            (session["user_id"],title,content))
            flash("Post published.")
            return redirect(url_for("home"))
        flash("Title and content are required.")
    return render_template("post_form.html",post=None)

@app.route("/post/<int:post_id>")
def view_post(post_id):
    with connect() as con:
        post=con.execute("""SELECT p.*,u.username FROM posts p JOIN users u ON u.id=p.user_id
                            WHERE p.id=?""",(post_id,)).fetchone()
        if not post: return "Post not found",404
        comments=con.execute("""SELECT c.*,u.username FROM comments c JOIN users u ON u.id=c.user_id
                                WHERE c.post_id=? ORDER BY c.id""",(post_id,)).fetchall()
    return render_template("post.html",post=post,comments=comments)

@app.route("/post/<int:post_id>/edit", methods=["GET","POST"])
@require_login
def edit_post(post_id):
    with connect() as con:
        post=con.execute("SELECT * FROM posts WHERE id=?",(post_id,)).fetchone()
        if not post: return "Post not found",404
        if post["user_id"] != session["user_id"]: return "Not allowed",403
        if request.method=="POST":
            title=request.form.get("title","").strip()
            content=request.form.get("content","").strip()
            if title and content:
                con.execute("UPDATE posts SET title=?,content=? WHERE id=?",(title,content,post_id))
                flash("Post updated.")
                return redirect(url_for("view_post",post_id=post_id))
            flash("Both fields are required.")
    return render_template("post_form.html",post=post)

@app.route("/post/<int:post_id>/delete", methods=["POST"])
@require_login
def delete_post(post_id):
    with connect() as con:
        post=con.execute("SELECT * FROM posts WHERE id=?",(post_id,)).fetchone()
        if not post: return "Post not found",404
        if post["user_id"] != session["user_id"]: return "Not allowed",403
        con.execute("DELETE FROM posts WHERE id=?",(post_id,))
    flash("Post deleted.")
    return redirect(url_for("home"))

@app.route("/post/<int:post_id>/comment", methods=["POST"])
@require_login
def comment(post_id):
    content=request.form.get("content","").strip()
    if content:
        with connect() as con:
            if con.execute("SELECT id FROM posts WHERE id=?",(post_id,)).fetchone():
                con.execute("INSERT INTO comments(post_id,user_id,content) VALUES(?,?,?)",
                            (post_id,session["user_id"],content))
    return redirect(url_for("view_post",post_id=post_id))

# REST-style JSON API
@app.route("/api/posts", methods=["GET","POST"])
def api_posts():
    if request.method=="GET":
        with connect() as con:
            rows=con.execute("""SELECT p.id,p.title,p.content,p.created_at,u.username
                                FROM posts p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC""").fetchall()
        return jsonify([dict(r) for r in rows])
    if "user_id" not in session: return jsonify(error="Login required"),401
    data=request.get_json(silent=True) or {}
    title=str(data.get("title","")).strip(); content=str(data.get("content","")).strip()
    if not title or not content: return jsonify(error="title and content required"),400
    with connect() as con:
        cur=con.execute("INSERT INTO posts(user_id,title,content) VALUES(?,?,?)",
                        (session["user_id"],title,content))
        return jsonify(message="Created",id=cur.lastrowid),201

@app.route("/api/posts/<int:post_id>", methods=["GET","PUT","DELETE"])
def api_post(post_id):
    with connect() as con:
        post=con.execute("SELECT * FROM posts WHERE id=?",(post_id,)).fetchone()
        if not post: return jsonify(error="Post not found"),404
        if request.method=="GET":
            comments=con.execute("""SELECT c.id,c.content,c.created_at,u.username FROM comments c
                                    JOIN users u ON u.id=c.user_id WHERE c.post_id=?""",(post_id,)).fetchall()
            result=dict(post); result.pop("user_id",None); result["comments"]=[dict(c) for c in comments]
            return jsonify(result)
        if "user_id" not in session: return jsonify(error="Login required"),401
        if post["user_id"] != session["user_id"]: return jsonify(error="Not allowed"),403
        if request.method=="PUT":
            data=request.get_json(silent=True) or {}
            title=str(data.get("title",post["title"])).strip()
            content=str(data.get("content",post["content"])).strip()
            if not title or not content: return jsonify(error="Empty fields"),400
            con.execute("UPDATE posts SET title=?,content=? WHERE id=?",(title,content,post_id))
            return jsonify(message="Updated")
        con.execute("DELETE FROM posts WHERE id=?",(post_id,))
        return jsonify(message="Deleted")

@app.route("/api/posts/<int:post_id>/comments", methods=["GET","POST"])
def api_comments(post_id):
    with connect() as con:
        if not con.execute("SELECT id FROM posts WHERE id=?",(post_id,)).fetchone():
            return jsonify(error="Post not found"),404
        if request.method=="GET":
            rows=con.execute("""SELECT c.id,c.content,c.created_at,u.username FROM comments c
                                JOIN users u ON u.id=c.user_id WHERE c.post_id=?""",(post_id,)).fetchall()
            return jsonify([dict(r) for r in rows])
        if "user_id" not in session: return jsonify(error="Login required"),401
        data=request.get_json(silent=True) or {}
        content=str(data.get("content","")).strip()
        if not content: return jsonify(error="content required"),400
        cur=con.execute("INSERT INTO comments(post_id,user_id,content) VALUES(?,?,?)",
                        (post_id,session["user_id"],content))
        return jsonify(message="Comment added",id=cur.lastrowid),201

if __name__=="__main__":
    init_db()
    app.run(debug=True)
