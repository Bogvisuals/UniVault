from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    send_from_directory
)

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from extensions import db
from models import User, Resource, Faculty, Department, Course
from auth import login_required, role_required

import os
import uuid


# =========================================================
# APPLICATION CONFIGURATION
# =========================================================

app = Flask(
    __name__,
    instance_path="/tmp/instance"
)

if os.environ.get("VERCEL"):
    app.instance_path = "/tmp"

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["UPLOAD_FOLDER"] = "/tmp/uploads"

app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024


# =========================================================
# ALLOWED FILE TYPES
# =========================================================

ALLOWED_EXTENSIONS = {
    "pdf",
    "doc",
    "docx",
    "ppt",
    "pptx",
    "xls",
    "xlsx",
    "txt"
}

ALLOWED_IMAGE_EXTENSIONS = {
    "jpg",
    "jpeg",
    "png",
    "gif",
    "webp"
}


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


def allowed_image(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_IMAGE_EXTENSIONS
    )


# =========================================================
# INITIALIZE DATABASE
# =========================================================

db.init_app(app)


# =========================================================
# DATABASE SETUP
# =========================================================

def setup_database():

    db.create_all()

    # -----------------------------------------------------
    # Add profile_picture to old users table if necessary
    # -----------------------------------------------------

    try:

        inspector = db.inspect(db.engine)

        tables = inspector.get_table_names()

        if "users" in tables:

            columns = inspector.get_columns("users")

            column_names = [
                column["name"]
                for column in columns
            ]

            if "profile_picture" not in column_names:

                with db.engine.connect() as connection:

                    connection.exec_driver_sql(
                        """
                        ALTER TABLE users
                        ADD COLUMN profile_picture VARCHAR(255)
                        """
                    )

                    connection.commit()

                print(
                    "Database updated: profile_picture column added."
                )

    except Exception as error:

        print(
            "Database setup warning:",
            error
        )


with app.app_context():
    setup_database()


# =========================================================
# HOME
# =========================================================

# @app.route("/")
# def home():

#     return redirect(
#         url_for("login")
#     )

@app.route("/")
def landing():
    return render_template("landing.html")


# =========================================================
# REGISTER
# =========================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    if request.method == "POST":

        full_name = request.form.get(
            "full_name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        if not full_name or not email or not password:

            flash(
                "Please fill in all fields.",
                "error"
            )

            return redirect(
                url_for("register")
            )

        if password != confirm_password:

            flash(
                "Passwords do not match.",
                "error"
            )

            return redirect(
                url_for("register")
            )

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:

            flash(
                "An account with this email already exists.",
                "error"
            )

            return redirect(
                url_for("register")
            )

        hashed_password = generate_password_hash(
            password
        )

        new_user = User(
            full_name=full_name,
            email=email,
            password=hashed_password,
            role="student"
        )

        db.session.add(new_user)

        db.session.commit()

        flash(
            "Registration successful. You can now log in.",
            "success"
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html"
    )


# =========================================================
# LOGIN
# =========================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        user = User.query.filter_by(
            email=email
        ).first()

        if user and check_password_hash(
            user.password,
            password
        ):

            session["user_id"] = user.id

            session["user_name"] = user.full_name

            session["user_role"] = user.role

            flash(
                "Login successful.",
                "success"
            )

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Invalid email or password.",
            "error"
        )

    return render_template(
        "login.html"
    )


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
@login_required
def dashboard():

    if session.get("user_role") == "admin":

        return redirect(
            url_for("admin_dashboard")
        )

    return redirect(
        url_for("student_dashboard")
    )


# =========================================================
# STUDENT DASHBOARD
# =========================================================

@app.route("/student/dashboard")
@login_required
@role_required("student")
def student_dashboard():

    return render_template(
        "student/dashboard.html"
    )


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@app.route("/admin/dashboard")
@login_required
@role_required("admin")
def admin_dashboard():

    return render_template(
        "admin/dashboard.html"
    )


# =========================================================
# MANAGE USERS
# =========================================================

@app.route("/admin/users")
@login_required
@role_required("admin")
def manage_users():

    users = User.query.order_by(
        User.created_at.desc()
    ).all()

    return render_template(
        "admin/manage_users.html",
        users=users
    )


# =========================================================
# CHANGE USER ROLE
# =========================================================

@app.route(
    "/admin/users/<int:user_id>/change-role",
    methods=["POST"]
)
@login_required
@role_required("admin")
def change_user_role(user_id):

    user = User.query.get_or_404(
        user_id
    )

    if user.id == session.get("user_id"):

        flash(
            "You cannot change your own role.",
            "error"
        )

        return redirect(
            url_for("manage_users")
        )

    if user.role == "admin":

        user.role = "student"

    else:

        user.role = "admin"

    db.session.commit()

    flash(
        f"{user.full_name}'s role has been changed to {user.role}.",
        "success"
    )

    return redirect(
        url_for("manage_users")
    )


# =========================================================
# DELETE USER
# =========================================================

@app.route(
    "/admin/users/<int:user_id>/delete",
    methods=["POST"]
)
@login_required
@role_required("admin")
def delete_user(user_id):

    user = User.query.get_or_404(
        user_id
    )

    if user.id == session.get("user_id"):

        flash(
            "You cannot delete your own account.",
            "error"
        )

        return redirect(
            url_for("manage_users")
        )

    db.session.delete(user)

    db.session.commit()

    flash(
        f"{user.full_name} has been deleted.",
        "success"
    )

    return redirect(
        url_for("manage_users")
    )


# =========================================================
# FACULTY MANAGEMENT
# =========================================================

@app.route("/admin/faculties")
@login_required
@role_required("admin")
def manage_faculties():

    faculties = Faculty.query.order_by(
        Faculty.name.asc()
    ).all()

    return render_template(
        "admin/faculties.html",
        faculties=faculties
    )


# =========================================================
# ADD FACULTY
# =========================================================

@app.route(
    "/admin/faculties/add",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def add_faculty():

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        description = request.form.get(
            "description",
            ""
        ).strip()

        if not name:

            flash(
                "Faculty name is required.",
                "error"
            )

            return redirect(
                url_for("add_faculty")
            )

        existing_faculty = Faculty.query.filter_by(
            name=name
        ).first()

        if existing_faculty:

            flash(
                "A faculty with this name already exists.",
                "error"
            )

            return redirect(
                url_for("add_faculty")
            )

        faculty = Faculty(
            name=name,
            description=description
        )

        db.session.add(faculty)

        db.session.commit()

        flash(
            "Faculty added successfully.",
            "success"
        )

        return redirect(
            url_for("manage_faculties")
        )

    return render_template(
        "admin/add_faculty.html"
    )


# =========================================================
# EDIT FACULTY
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/edit",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def edit_faculty(faculty_id):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        description = request.form.get(
            "description",
            ""
        ).strip()

        if not name:

            flash(
                "Faculty name is required.",
                "error"
            )

            return redirect(
                url_for(
                    "edit_faculty",
                    faculty_id=faculty.id
                )
            )

        existing_faculty = Faculty.query.filter(
            Faculty.name == name,
            Faculty.id != faculty.id
        ).first()

        if existing_faculty:

            flash(
                "Another faculty with this name already exists.",
                "error"
            )

            return redirect(
                url_for(
                    "edit_faculty",
                    faculty_id=faculty.id
                )
            )

        faculty.name = name

        faculty.description = description

        db.session.commit()

        flash(
            "Faculty updated successfully.",
            "success"
        )

        return redirect(
            url_for("manage_faculties")
        )

    return render_template(
        "admin/edit_faculty.html",
        faculty=faculty
    )


# =========================================================
# DELETE FACULTY
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/delete",
    methods=["POST"]
)
@login_required
@role_required("admin")
def delete_faculty(faculty_id):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    db.session.delete(faculty)

    db.session.commit()

    flash(
        "Faculty deleted successfully.",
        "success"
    )

    return redirect(
        url_for("manage_faculties")
    )


# =========================================================
# MANAGE DEPARTMENTS UNDER A FACULTY
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/departments"
)
@login_required
@role_required("admin")
def manage_departments(faculty_id):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    departments = Department.query.filter_by(
        faculty_id=faculty.id
    ).order_by(
        Department.name.asc()
    ).all()

    return render_template(
        "admin/departments.html",
        faculty=faculty,
        departments=departments
    )


# =========================================================
# ADD DEPARTMENT
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/departments/add",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def add_department(faculty_id):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        if not name:

            flash(
                "Department name is required.",
                "error"
            )

            return redirect(
                url_for(
                    "add_department",
                    faculty_id=faculty.id
                )
            )

        # Check duplicate department inside
        # the same faculty
        existing_department = Department.query.filter_by(
            name=name,
            faculty_id=faculty.id
        ).first()

        if existing_department:

            flash(
                "This department already exists under this faculty.",
                "error"
            )

            return redirect(
                url_for(
                    "add_department",
                    faculty_id=faculty.id
                )
            )

        department = Department(
            name=name,
            faculty_id=faculty.id
        )

        db.session.add(
            department
        )

        db.session.commit()

        flash(
            "Department added successfully.",
            "success"
        )

        return redirect(
            url_for(
                "manage_departments",
                faculty_id=faculty.id
            )
        )

    return render_template(
        "admin/add_department.html",
        faculty=faculty
    )


# =========================================================
# EDIT DEPARTMENT
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/departments/<int:department_id>/edit",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def edit_department(
    faculty_id,
    department_id
):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    department = Department.query.filter_by(
        id=department_id,
        faculty_id=faculty.id
    ).first_or_404()

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        if not name:

            flash(
                "Department name is required.",
                "error"
            )

            return redirect(
                url_for(
                    "edit_department",
                    faculty_id=faculty.id,
                    department_id=department.id
                )
            )

        existing_department = Department.query.filter(
            Department.name == name,
            Department.faculty_id == faculty.id,
            Department.id != department.id
        ).first()

        if existing_department:

            flash(
                "Another department with this name already exists under this faculty.",
                "error"
            )

            return redirect(
                url_for(
                    "edit_department",
                    faculty_id=faculty.id,
                    department_id=department.id
                )
            )

        department.name = name

        db.session.commit()

        flash(
            "Department updated successfully.",
            "success"
        )

        return redirect(
            url_for(
                "manage_departments",
                faculty_id=faculty.id
            )
        )

    return render_template(
        "admin/edit_department.html",
        faculty=faculty,
        department=department
    )


# =========================================================
# DELETE DEPARTMENT
# =========================================================

@app.route(
    "/admin/faculties/<int:faculty_id>/departments/<int:department_id>/delete",
    methods=["POST"]
)
@login_required
@role_required("admin")
def delete_department(
    faculty_id,
    department_id
):

    faculty = Faculty.query.get_or_404(
        faculty_id
    )

    department = Department.query.filter_by(
        id=department_id,
        faculty_id=faculty.id
    ).first_or_404()

    db.session.delete(
        department
    )

    db.session.commit()

    flash(
        "Department deleted successfully.",
        "success"
    )

    return redirect(
        url_for(
            "manage_departments",
            faculty_id=faculty.id
        )
    )


# =========================================================
# PROFILE
# =========================================================

@app.route("/profile")
@login_required
def profile():

    user = User.query.get_or_404(
        session["user_id"]
    )

    return render_template(
        "profile.html",
        user=user
    )


# =========================================================
# EDIT PROFILE
# =========================================================

@app.route(
    "/profile/edit",
    methods=["GET", "POST"]
)
@login_required
def edit_profile():

    user = User.query.get_or_404(
        session["user_id"]
    )

    if request.method == "POST":

        full_name = request.form.get(
            "full_name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        profile_picture = request.files.get(
            "profile_picture"
        )

        if not full_name or not email:

            flash(
                "Name and email are required.",
                "error"
            )

            return redirect(
                url_for("edit_profile")
            )

        existing_user = User.query.filter(
            User.email == email,
            User.id != user.id
        ).first()

        if existing_user:

            flash(
                "That email address is already in use.",
                "error"
            )

            return redirect(
                url_for("edit_profile")
            )

        user.full_name = full_name

        user.email = email

        if (
            profile_picture
            and profile_picture.filename != ""
        ):

            if not allowed_image(
                profile_picture.filename
            ):

                flash(
                    "Invalid profile picture format. "
                    "Use JPG, JPEG, PNG, GIF or WEBP.",
                    "error"
                )

                return redirect(
                    url_for("edit_profile")
                )

            extension = profile_picture.filename.rsplit(
                ".",
                1
            )[1].lower()

            filename = (
                str(uuid.uuid4())
                + "."
                + extension
            )

            os.makedirs(
                app.config["UPLOAD_FOLDER"],
                exist_ok=True
            )

            file_path = os.path.join(
                app.config["UPLOAD_FOLDER"],
                filename
            )

            profile_picture.save(
                file_path
            )

            if user.profile_picture:

                old_path = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    user.profile_picture
                )

                if os.path.exists(old_path):

                    try:

                        os.remove(
                            old_path
                        )

                    except OSError:

                        pass

            user.profile_picture = filename

        db.session.commit()

        session["user_name"] = user.full_name

        flash(
            "Your profile has been updated successfully.",
            "success"
        )

        return redirect(
            url_for("profile")
        )

    return render_template(
        "edit_profile.html",
        user=user
    )


# =========================================================
# SERVE UPLOADED FILES
# =========================================================

@app.route(
    "/uploads/<filename>"
)
@login_required
def uploaded_file(filename):

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )


# =========================================================
# RESOURCES
# =========================================================

@app.route("/resources")
@login_required
def resources():

    search = request.args.get(
        "search",
        ""
    ).strip()

    course = request.args.get(
        "course",
        ""
    ).strip()

    department = request.args.get(
        "department",
        ""
    ).strip()

    faculty_id = request.args.get(
        "faculty_id",
        ""
    ).strip()

    level = request.args.get(
        "level",
        ""
    ).strip()

    # -----------------------------------------
    # BASE QUERY
    # -----------------------------------------

    query = Resource.query

    # -----------------------------------------
    # SEARCH
    # -----------------------------------------

    if search:

        query = query.filter(
            db.or_(
                Resource.title.ilike(
                    f"%{search}%"
                ),

                Resource.course.ilike(
                    f"%{search}%"
                ),

                Resource.department.ilike(
                    f"%{search}%"
                ),

                Resource.description.ilike(
                    f"%{search}%"
                )
            )
        )

    # -----------------------------------------
    # FACULTY FILTER
    # -----------------------------------------

    if faculty_id:

        selected_faculty = Faculty.query.get(
            faculty_id
        )

        if selected_faculty:

            faculty_departments = [
                dept.name
                for dept in selected_faculty.departments
            ]

            if faculty_departments:

                query = query.filter(
                    Resource.department.in_(
                        faculty_departments
                    )
                )

            else:

                # Faculty has no departments,
                # therefore no resources should appear.
                query = query.filter(
                    db.false()
                )

    # -----------------------------------------
    # DEPARTMENT FILTER
    # -----------------------------------------

    if department:

        query = query.filter(
            Resource.department == department
        )

    # -----------------------------------------
    # COURSE FILTER
    # -----------------------------------------

    if course:

        query = query.filter(
            Resource.course == course
        )

    # -----------------------------------------
    # LEVEL FILTER
    # -----------------------------------------

    if level:

        query = query.filter(
            Resource.level == level
        )

    # -----------------------------------------
    # GET RESOURCES
    # -----------------------------------------

    resources_list = query.order_by(
        Resource.created_at.desc()
    ).all()

    # -----------------------------------------
    # GET COURSES
    # -----------------------------------------

    courses = db.session.query(
        Resource.course
    ).distinct().order_by(
        Resource.course
    ).all()

    # -----------------------------------------
    # GET DEPARTMENTS
    # FROM DEPARTMENT TABLE
    # -----------------------------------------

    departments = Department.query.order_by(
        Department.name.asc()
    ).all()

    # -----------------------------------------
    # GET FACULTIES
    # -----------------------------------------

    faculties = Faculty.query.order_by(
        Faculty.name.asc()
    ).all()

    # -----------------------------------------
    # RETURN PAGE
    # -----------------------------------------

    return render_template(
        "resources.html",

        resources=resources_list,

        courses=[
            item[0]
            for item in courses
        ],

        departments=departments,

        faculties=faculties,

        search=search,

        selected_course=course,

        selected_department=department,

        selected_faculty=faculty_id,

        selected_level=level
    )

# =========================================================
# DOWNLOAD RESOURCE
# =========================================================

@app.route(
    "/resources/download/<int:resource_id>"
)
@login_required
def download_resource(resource_id):

    resource = Resource.query.get_or_404(
        resource_id
    )

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        resource.file_name,
        as_attachment=True
    )


# =========================================================
# UPLOAD RESOURCE
# =========================================================

@app.route(
    "/admin/resources/upload",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
def upload_resource():

    if request.method == "POST":

        title = request.form.get(
            "title",
            ""
        ).strip()

        description = request.form.get(
            "description",
            ""
        ).strip()

        course = request.form.get(
            "course",
            ""
        ).strip()

        department = request.form.get(
            "department",
            ""
        ).strip()

        level = request.form.get(
            "level",
            ""
        ).strip()

        file = request.files.get(
            "file"
        )

        if (
            not title
            or not course
            or not department
            or not level
        ):

            flash(
                "Please fill in all required fields.",
                "error"
            )

            return redirect(
                url_for("upload_resource")
            )

        if not file or file.filename == "":

            flash(
                "Please select a file.",
                "error"
            )

            return redirect(
                url_for("upload_resource")
            )

        if not allowed_file(
            file.filename
        ):

            flash(
                "This file type is not allowed.",
                "error"
            )

            return redirect(
                url_for("upload_resource")
            )

        os.makedirs(
            app.config["UPLOAD_FOLDER"],
            exist_ok=True
        )

        original_filename = secure_filename(
            file.filename
        )

        extension = ""

        if "." in original_filename:

            extension = original_filename.rsplit(
                ".",
                1
            )[1].lower()

        filename = (
            str(uuid.uuid4())
            + "."
            + extension
        )

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        file.save(
            file_path
        )

        resource = Resource(

            title=title,

            description=description,

            file_name=filename,

            file_path=file_path,

            course=course,

            department=department,

            level=level,

            uploaded_by=session["user_id"]
        )

        db.session.add(
            resource
        )

        db.session.commit()

        flash(
            "Resource uploaded successfully.",
            "success"
        )

        return redirect(
            url_for("resources")
        )

    return render_template(
        "admin/upload_resource.html"
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    flash(
        "You have been logged out.",
        "success"
    )

    return redirect(
        url_for("login")
    )


# =========================================================
# START APPLICATION
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )