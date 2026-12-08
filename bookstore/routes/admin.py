import os
import uuid
from datetime import datetime, timedelta

from bookstore.config import Config
from bookstore.extensions import db
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from bookstore.forms import BookForm, CategoryForm, OrderStatusForm
from bookstore.models import Book, Category, Order, OrderStatusHistory
from sqlalchemy import func, or_, select
from werkzeug.utils import secure_filename

admin_bp = Blueprint("admin", __name__)


def remove_book_image(filename):
    """Xóa file ảnh bìa nếu tồn tại; bỏ qua lỗi hệ thống tệp như trước."""
    if not filename:
        return

    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    if os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass


def save_book_image(file_storage, old_filename=None):
    """Lưu ảnh bìa với tên ngẫu nhiên duy nhất và xóa ảnh cũ"""
    if not file_storage or not file_storage.filename:
        return old_filename

    ext = os.path.splitext(secure_filename(file_storage.filename))[1].lower()
    new_filename = f"book_{uuid.uuid4().hex[:12]}{ext}"
    upload_folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_folder, exist_ok=True)
    file_path = os.path.join(upload_folder, new_filename)
    file_storage.save(file_path)

    remove_book_image(old_filename)

    return new_filename


@admin_bp.route("", strict_slashes=False)
@admin_bp.route("/", strict_slashes=False)
@admin_bp.route("/dashboard", strict_slashes=False)
def dashboard():
    """Tổng quan doanh thu, đơn hàng mới, đầu sách và tồn kho thấp."""
    total_books = db.session.scalar(select(func.count(Book.id))) or 0
    pending_orders = db.session.scalar(
        select(func.count(Order.id)).where(Order.status == Order.STATUS_PENDING)
    ) or 0
    now = datetime.now()
    monthly_revenue = (
        db.session.scalar(
            select(func.sum(Order.total_amount))
            .where(Order.status == Order.STATUS_COMPLETED)
            .where(func.strftime("%m", Order.created_at) == f"{now.month:02d}")
            .where(func.strftime("%Y", Order.created_at) == str(now.year))
        )
        or 0.0
    )
    low_stock_count = db.session.scalar(
        select(func.count(Book.id)).where(Book.stock <= 5)
    ) or 0
    latest_orders = db.session.scalars(
        select(Order).order_by(Order.created_at.desc()).limit(5)
    ).unique().all()
    low_stock_books = db.session.scalars(
        select(Book).where(Book.stock <= 5).order_by(Book.stock.asc()).limit(8)
    ).all()

    revenue_data_raw = db.session.execute(
        select(
            func.strftime("%d/%m", Order.created_at).label("day"),
            func.sum(Order.total_amount).label("revenue"),
        )
        .where(Order.status == Order.STATUS_COMPLETED)
        .where(Order.created_at >= now - timedelta(days=6))
        .group_by("day")
        .order_by(Order.created_at.asc())
    ).all()

    chart_days = [(now - timedelta(days=i)).strftime("%d/%m") for i in range(6, -1, -1)]
    revenue_map = {row.day: float(row.revenue or 0) for row in revenue_data_raw}
    chart_values = [revenue_map.get(day, 0.0) for day in chart_days]

    return render_template(
        "admin/dashboard.html",
        total_books=total_books,
        pending_orders=pending_orders,
        monthly_revenue=monthly_revenue,
        low_stock_count=low_stock_count,
        latest_orders=latest_orders,
        low_stock_books=low_stock_books,
        current_month=now.month,
        chart_days=chart_days,
        chart_values=chart_values,
    )


@admin_bp.route("/books", strict_slashes=False)
def books():
    """Liệt kê, tìm kiếm, lọc và phân trang sách trong kho."""
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    stock_filter = request.args.get("stock_filter", "all")
    page = request.args.get("page", 1, type=int)

    query = select(Book)

    if q:
        query = query.where(
            or_(Book.title.ilike(f"%{q}%"), Book.author.ilike(f"%{q}%"))
        )

    if category_id:
        query = query.where(Book.category_id == category_id)

    if stock_filter == "in_stock":
        query = query.where(Book.stock > 5)
    elif stock_filter == "low_stock":
        query = query.where(Book.stock > 0, Book.stock <= 5)
    elif stock_filter == "out_of_stock":
        query = query.where(Book.stock == 0)

    books_pagination = db.paginate(
        query.order_by(Book.id.desc()),
        page=page,
        per_page=Config.ITEMS_PER_PAGE_ADMIN_BOOKS,
        error_out=False,
    )
    categories = db.session.scalars(select(Category).order_by(Category.name)).all()
    total_books_count = db.session.scalar(select(func.count(Book.id))) or 0

    return render_template(
        "admin/books/index.html",
        books=books_pagination.items,
        pagination=books_pagination,
        categories=categories,
        current_category=category_id,
        current_stock=stock_filter,
        search_query=q,
        total_books_count=total_books_count,
    )


@admin_bp.route("/books/new", methods=["GET", "POST"])
def book_new():
    """Hiển thị và xử lý form thêm sách."""
    return handle_book_form()


@admin_bp.route("/books/<int:id>/edit", methods=["GET", "POST"])
def book_edit(id):
    """Tìm sách theo ID rồi hiển thị form chỉnh sửa."""
    book = db.session.get(Book, id)
    if not book:
        abort(404)
    return handle_book_form(book)


def handle_book_form(book=None):
    """Dùng chung form thêm/sửa, kiểm tra tên trùng và lưu ảnh bìa."""
    is_edit = book is not None
    form = BookForm(obj=book) if is_edit else BookForm()

    categories = db.session.scalars(select(Category).order_by(Category.name)).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if form.validate_on_submit():
        cleaned_title = (form.title.data or "").strip()
        existing = db.session.scalar(
            select(Book).where(func.lower(Book.title) == cleaned_title.lower())
        )
        if existing and (book is None or existing.id != book.id):
            form.title.errors.append("Tên sách đã tồn tại trong hệ thống.")
            return render_template(
                "admin/books/form.html", form=form, book=book, is_edit=is_edit
            )

        cover_filename = book.cover_image if book else None
        if form.cover_image.data:
            cover_filename = save_book_image(form.cover_image.data, cover_filename)

        if not book:
            book = Book()
            db.session.add(book)
        book.title = cleaned_title
        book.author = (form.author.data or "").strip()
        book.publisher = form.publisher.data.strip() if form.publisher.data else None
        book.category_id = form.category_id.data or 0
        book.publication_year = form.publication_year.data
        book.price = form.price.data or 0.0
        book.stock = form.stock.data or 0
        book.description = form.description.data.strip() if form.description.data else None
        book.cover_image = cover_filename

        flash(
            f"✓ Đã {'cập nhật' if is_edit else 'thêm'} sách "
            f"'{book.title}' thành công.",
            "success",
        )
        db.session.commit()
        return redirect(url_for("admin.books"))

    return render_template(
        "admin/books/form.html", form=form, book=book, is_edit=is_edit
    )


@admin_bp.route("/books/<int:id>/delete", methods=["POST"])
def book_delete(id):
    """Xóa sách chưa được dùng trong đơn hàng và ảnh bìa nếu có."""
    book = db.session.get(Book, id)
    if not book:
        abort(404)

    if book.is_in_order():
        flash(f"✕ Không thể xoá sách '{book.title}': Đã có trong đơn hàng!", "error")
        return redirect(url_for("admin.books"))

    title = book.title
    remove_book_image(book.cover_image)
    db.session.delete(book)
    db.session.commit()
    flash(f"✓ Đã xoá sách '{title}' thành công.", "success")
    return redirect(url_for("admin.books"))


@admin_bp.route("/categories", methods=["GET", "POST"], strict_slashes=False)
def categories():
    """Hiển thị danh mục kèm số sách và xử lý thêm/sửa danh mục."""
    edit_id = request.args.get("edit_id", type=int)
    edit_category = db.session.get(Category, edit_id) if edit_id else None
    is_edit = edit_category is not None

    form = CategoryForm(obj=edit_category) if is_edit else CategoryForm()

    if form.validate_on_submit():
        cleaned_name = (form.name.data or "").strip()
        existing = db.session.scalar(
            select(Category).where(func.lower(Category.name) == cleaned_name.lower())
        )
        if existing and (not edit_category or existing.id != edit_category.id):
            form.name.errors = [*form.name.errors, "Danh mục đã tồn tại."]
        else:
            category_data = {
                "name": cleaned_name,
                "description": (
                    form.description.data.strip() if form.description.data else None
                ),
            }
            if not edit_category:
                edit_category = Category()
                db.session.add(edit_category)
            for field, value in category_data.items():
                setattr(edit_category, field, value)
            action = "cập nhật" if is_edit else "thêm"
            flash(f"✓ Đã {action} danh mục '{edit_category.name}'.", "success")

            db.session.commit()
            return redirect(url_for("admin.categories"))

    categories_with_count = db.session.execute(
        select(Category, func.count(Book.id).label("book_count"))
        .outerjoin(Book, Category.id == Book.category_id)
        .group_by(Category.id)
        .order_by(Category.name.asc())
    ).all()

    return render_template(
        "admin/categories/index.html",
        categories_data=categories_with_count,
        form=form,
        edit_category=edit_category,
    )


@admin_bp.route("/categories/<int:id>/delete", methods=["POST"])
def category_delete(id):
    """Chỉ xóa danh mục khi không còn sách thuộc danh mục đó."""
    category = db.session.get(Category, id)
    if not category:
        abort(404)

    book_count = (
        db.session.scalar(select(func.count(Book.id)).where(Book.category_id == id))
        or 0
    )

    if book_count > 0:
        flash(f'✕ Không thể xoá "{category.name}": còn {book_count} sách.', "error")
        return redirect(url_for("admin.categories"))

    cat_name = category.name
    db.session.delete(category)
    db.session.commit()
    flash(f'✓ Đã xoá danh mục "{cat_name}" thành công.', "success")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/orders", strict_slashes=False)
def orders():
    """Liệt kê, lọc, tìm kiếm và phân trang đơn hàng."""
    status_tab = request.args.get("status", "all")
    q = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)

    status_counts = dict(db.session.execute(
        select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all())
    total_orders = sum(status_counts.values())

    filters = []
    if status_tab != "all" and status_tab in Order.STATUS_CHOICES:
        filters.append(Order.status == status_tab)
    if q:
        id_search = int(q.replace("#", "")) if q.replace("#", "").isdigit() else None
        search_filters = [
            Order.customer_name.ilike(f"%{q}%"),
            Order.customer_phone.ilike(f"%{q}%"),
        ]
        if id_search is not None:
            search_filters.append(Order.id == id_search)
        filters.append(or_(*search_filters))

    query = select(Order).where(*filters).order_by(Order.created_at.desc())
    filter_total_count, filter_total_amount = db.session.execute(
        select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_amount), 0),
        ).where(*filters)
    ).one()
    orders_pagination = db.paginate(
        query, page=page, per_page=Config.ITEMS_PER_PAGE_ADMIN_ORDERS, error_out=False
    )

    return render_template(
        "admin/orders/index.html",
        orders=orders_pagination.items,
        pagination=orders_pagination,
        status_tab=status_tab,
        status_counts=status_counts,
        total_orders=total_orders,
        search_query=q,
        filter_total_count=filter_total_count,
        filter_total_amount=filter_total_amount,
    )


@admin_bp.route("/orders/<int:id>", strict_slashes=False)
def order_detail(id):
    """Hiển thị thông tin đơn hàng và các trạng thái có thể chuyển tới."""
    order = db.session.get(Order, id)
    if not order:
        abort(404)

    status_form = OrderStatusForm()
    valid_transitions = [
        status
        for status in Order.STATUS_CHOICES
        if order.can_transition_to(status)
    ]
    status_form.new_status.choices = [(s, s) for s in valid_transitions]

    return render_template(
        "admin/orders/detail.html",
        order=order,
        status_form=status_form,
        valid_transitions=valid_transitions,
    )


@admin_bp.route("/orders/<int:id>/update-status", methods=["POST"])
def order_update_status(id):
    """Đổi trạng thái hợp lệ, ghi lịch sử và hoàn kho khi hủy đơn."""
    order = db.session.get(Order, id)
    if not order:
        abort(404)

    if order.is_terminal_status():
        flash(
            "Đơn hàng đã hoàn tất hoặc đã huỷ, "
            "không thể thay đổi trạng thái nữa.",
            "warning",
        )
        return redirect(url_for("admin.order_detail", id=order.id))

    new_status = request.form.get("new_status")
    action_type = request.form.get("action_type")
    note = request.form.get("note", "").strip()

    if action_type == "cancel":
        new_status = Order.STATUS_CANCELLED
        note = note or "Quản trị viên huỷ đơn hàng"

    if not new_status or not order.can_transition_to(new_status):
        flash("Chuyển đổi trạng thái không hợp lệ.", "error")
        return redirect(url_for("admin.order_detail", id=order.id))

    old_status = order.status
    order.status = new_status

    if new_status == Order.STATUS_CANCELLED and old_status != Order.STATUS_CANCELLED:
        for item in order.items:
            item.book.stock += item.quantity
        flash(
            f"✓ Đã huỷ đơn hàng #{order.id} và "
            "hoàn lại số lượng tồn kho.",
            "info",
        )
    else:
        flash(
            f"✓ Đã chuyển trạng thái đơn hàng #{order.id} sang '{new_status}'.",
            "success",
        )

    db.session.add(OrderStatusHistory(
        order_id=order.id,
        status=new_status,
        note=note or f"Chuyển từ {old_status} sang {new_status}",
    ))
    db.session.commit()

    return redirect(url_for("admin.order_detail", id=order.id))
