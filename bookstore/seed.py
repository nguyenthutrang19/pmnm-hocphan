from datetime import datetime, timedelta

from app import create_app
from bookstore.extensions import db
from bookstore.models import Book, Category, Order, OrderItem, OrderStatusHistory


def _create_order(data, now):
    """Tạo đơn hàng mẫu và toàn bộ lịch sử trạng thái đi kèm."""
    order_data = data.copy()
    created_ago = order_data.pop("created_ago")
    history = order_data.pop("history", ())
    order = Order(**order_data, created_at=now - created_ago)
    db.session.add(order)
    db.session.flush()

    db.session.add_all(
        OrderStatusHistory(
            order_id=order.id,
            status=status,
            note=note,
            created_at=now - elapsed,
        )
        for status, note, elapsed in history
    )
    return order


def seed():
    """Nạp danh mục, sách, đơn hàng và lịch sử mẫu để minh họa các màn hình."""
    app = create_app()
    with app.app_context():
        # Không tạo dữ liệu trùng nếu cơ sở dữ liệu đã có danh mục.
        if db.session.scalar(db.select(Category).limit(1)):
            print("Dữ liệu đã tồn tại, bỏ qua seed.")
            return

        print("Đang khởi tạo dữ liệu mẫu cho Nhà sách Sông Hương...")

        # Sáu danh mục; danh mục Thiết kế để trống nhằm thử chức năng xóa.
        categories_data = [
            ("Lập trình", "Sách học lập trình từ cơ bản đến nâng cao."),
            ("Cơ sở dữ liệu", "Hệ quản trị CSDL, thiết kế CSDL quan hệ và NoSQL."),
            ("Công cụ", "Các công cụ quản lý mã nguồn, triển khai."),
            ("Mạng", "Mạng máy tính, an toàn thông tin và viễn thông."),
            ("Kỹ năng lập trình", "Kỹ năng viết code sạch, kiến trúc phần mềm."),
            ("Thiết kế", "Thiết kế UI/UX, đồ họa phần mềm."),
        ]
        categories = {
            name: Category(name=name, description=description)
            for name, description in categories_data
        }
        db.session.add_all(categories.values())
        db.session.flush()

        # Tồn kho gồm các mức còn hàng, sắp hết và hết hàng để thử giao diện quản lý.
        books_data = [
            (
                "Lập trình Python cơ bản", "Nguyễn Văn A", "NXB Đại học Huế",
                2024, 95000.0, 28, "Lập trình",
                "Cuốn sách cung cấp kiến thức nền tảng về ngôn ngữ Python, từ cú pháp cơ bản, cấu trúc dữ liệu đến lập trình hướng đối tượng và xử lý tệp tin.",
            ),
            (
                "Giáo trình Flask", "Miguel Grinberg", "NXB Đại học Huế",
                2023, 120000.0, 19, "Lập trình",
                "Hướng dẫn toàn diện về xây dựng ứng dụng web hiện đại với Flask framework, SQLAlchemy và Jinja2.",
            ),
            (
                "Cơ sở dữ liệu", "Trần Văn B", "NXB Khoa học Tự nhiên",
                2022, 85000.0, 0, "Cơ sở dữ liệu",
                "Giáo trình nhập môn cơ sở dữ liệu quan hệ, đại số quan hệ và chuẩn hóa dữ liệu.",
            ),
            (
                "Pro Git", "Scott Chacon", "NXB Thông tin & Truyền thông",
                2021, 150000.0, 14, "Công cụ",
                "Cẩm nang chuyên sâu về Git, quản lý phân nhánh, rebase và làm việc nhóm hiệu quả.",
            ),
            (
                "Mạng máy tính", "Lê Văn C", "NXB Đại học Quốc gia",
                2023, 110000.0, 12, "Mạng",
                "Kiến trúc mạng TCP/IP, định tuyến, giao thức tầng ứng dụng và bảo mật kết nối mạng.",
            ),
            (
                "Clean Code", "Robert C. Martin", "NXB Trẻ",
                2008, 180000.0, 5, "Kỹ năng lập trình",
                "Kinh điển về nghệ thuật viết mã nguồn rõ ràng, dễ bảo trì và tái cấu trúc code chuyên nghiệp.",
            ),
            (
                "Design Patterns: Mẫu thiết kế", "Gang of Four", "NXB Khoa học",
                2020, 210000.0, 8, "Kỹ năng lập trình",
                "Tổng hợp 23 mẫu thiết kế phần mềm hướng đối tượng kinh điển.",
            ),
            (
                "Học máy cơ bản", "Vũ Hữu Tiệp", "NXB Đại học Quốc gia",
                2022, 165000.0, 10, "Lập trình",
                "Giới thiệu các thuật toán Machine Learning phổ biến và ứng dụng thực tiễn với Python.",
            ),
        ]
        books = [
            Book(
                title=title,
                author=author,
                publisher=publisher,
                publication_year=year,
                price=price,
                stock=stock,
                category_id=categories[category].id,
                description=description,
            )
            for title, author, publisher, year, price, stock, category, description
            in books_data
        ]
        db.session.add_all(books)
        db.session.flush()

        # Sáu đơn minh họa trạng thái và lịch sử; đơn #12 có chi tiết sản phẩm.
        now = datetime.utcnow()
        orders_data = [
            {
                "customer_name": "Nguyễn Văn An",
                "customer_phone": "0912345678",
                "customer_email": "nguyenvanan@example.com",
                "shipping_address": "12 Lê Lợi, phường Thuận Hoá, Huế",
                "note": "Giao giờ hành chính",
                "payment_method": "Tiền mặt",
                "shipping_fee": 0.0,
                "total_amount": 460000.0,
                "status": Order.STATUS_PENDING,
                "created_ago": timedelta(hours=2),
                "history": [
                    (
                        Order.STATUS_PENDING,
                        "Khách hàng đặt hàng trực tuyến",
                        timedelta(hours=2),
                    )
                ],
            },
            {
                "customer_name": "Trần Thị Bình",
                "customer_phone": "0987654321",
                "shipping_address": "45 Hùng Vương, phường Phú Nhuận, Huế",
                "payment_method": "Chuyển khoản",
                "shipping_fee": 0.0,
                "total_amount": 215000.0,
                "status": Order.STATUS_SHIPPING,
                "created_ago": timedelta(days=1, hours=3),
                "history": [
                    (Order.STATUS_PENDING, "Đặt hàng", timedelta(days=1, hours=3)),
                    (
                        Order.STATUS_SHIPPING,
                        "Đã bàn giao cho đơn vị vận chuyển",
                        timedelta(days=1, hours=1),
                    ),
                ],
            },
            {
                "customer_name": "Lê Hoàng Cường",
                "customer_phone": "0901234567",
                "shipping_address": "88 Nguyễn Huệ, phường Vĩnh Ninh, Huế",
                "payment_method": "Tiền mặt",
                "shipping_fee": 20000.0,
                "total_amount": 180000.0,
                "status": Order.STATUS_COMPLETED,
                "created_ago": timedelta(days=2),
                "history": [
                    (Order.STATUS_PENDING, "Đặt hàng", timedelta(days=2)),
                    (
                        Order.STATUS_SHIPPING,
                        "Đang giao",
                        timedelta(days=1, hours=10),
                    ),
                    (
                        Order.STATUS_COMPLETED,
                        "Khách đã nhận và thanh toán đủ",
                        timedelta(days=1),
                    ),
                ],
            },
            {
                "customer_name": "Phạm Minh Dũng",
                "customer_phone": "0934567890",
                "shipping_address": "120 Đinh Tiên Hoàng, Huế",
                "payment_method": "Tiền mặt",
                "shipping_fee": 20000.0,
                "total_amount": 95000.0,
                "status": Order.STATUS_CANCELLED,
                "created_ago": timedelta(days=3),
                "history": [
                    (Order.STATUS_PENDING, "Đặt hàng", timedelta(days=3)),
                    (
                        Order.STATUS_CANCELLED,
                        "Khách hàng yêu cầu đổi địa chỉ nhưng sau đó huỷ đơn",
                        timedelta(days=2, hours=12),
                    ),
                ],
            },
            {
                "customer_name": "Hoàng Thu Hà",
                "customer_phone": "0987654321",
                "shipping_address": "32 Trần Hưng Đạo, Huế",
                "payment_method": "Tiền mặt",
                "shipping_fee": 0.0,
                "total_amount": 300000.0,
                "status": Order.STATUS_PENDING,
                "created_ago": timedelta(days=1),
                "history": [
                    (
                        Order.STATUS_PENDING,
                        "Đặt hàng trực tuyến",
                        timedelta(days=1),
                    )
                ],
            },
            {
                "customer_name": "Võ Quốc Khánh",
                "customer_phone": "0901234567",
                "shipping_address": "15 Bến Nghé, Huế",
                "payment_method": "Chuyển khoản",
                "shipping_fee": 0.0,
                "total_amount": 215000.0,
                "status": Order.STATUS_PENDING,
                "created_ago": timedelta(days=2),
                "history": [
                    (
                        Order.STATUS_PENDING,
                        "Đặt hàng trực tuyến",
                        timedelta(days=2),
                    )
                ],
            },
        ]
        orders = [_create_order(data, now) for data in orders_data]

        # Gắn ba sách vào đơn #12, giữ nguyên giá và số lượng mẫu.
        order_12 = orders[0]
        db.session.add_all(
            [
                OrderItem(
                    order_id=order_12.id,
                    book_id=books[index].id,
                    quantity=quantity,
                    unit_price=price,
                    subtotal=subtotal,
                )
                for index, quantity, price, subtotal in [
                    (0, 2, 95000.0, 190000.0),
                    (1, 1, 120000.0, 120000.0),
                    (3, 1, 150000.0, 150000.0),
                ]
            ]
        )

        # Bốn đơn hoàn tất không có chi tiết để biểu đồ doanh thu 7 ngày có dữ liệu.
        for day, amount in enumerate([250000.0, 480000.0, 320000.0, 200000.0], start=1):
            _create_order(
                {
                    "customer_name": f"Khách hàng {day}",
                    "customer_phone": "0911223344",
                    "shipping_address": "Thành phố Huế",
                    "payment_method": "Tiền mặt",
                    "shipping_fee": 0.0,
                    "total_amount": amount,
                    "status": Order.STATUS_COMPLETED,
                    "created_ago": timedelta(days=day),
                },
                now,
            )

        db.session.commit()
        print("✓ Khởi tạo dữ liệu mẫu thành công!")


if __name__ == "__main__":
    seed()
