# AWS Document Translator

## 1. Giới thiệu

AWS Document Translator là dự án dịch văn bản và tài liệu, gồm backend Python chạy trên AWS Lambda và giao diện web mẫu. Backend sử dụng Amazon Translate để dịch, Amazon S3 để nhận và lưu tài liệu, DynamoDB để lưu lịch sử.

**Lưu ý:** Giao diện hiện chỉ mô phỏng kết quả trên trình duyệt; chưa kết nối với API backend. Các API backend được triển khai riêng.

## 2. Chức năng

### Backend

- Dịch văn bản đồng bộ; hỗ trợ ngôn ngữ nguồn `auto` và giới hạn 5.000 ký tự.
- Tạo yêu cầu dịch tài liệu, cấp presigned URL để tải tệp lên S3 và khởi chạy job Amazon Translate khi nhận sự kiện S3.
- Kiểm tra trạng thái job, cấp presigned URL tải kết quả và lưu lịch sử theo người dùng.
- Hỗ trợ tệp `.txt`, `.html`, `.docx`, `.pptx`, `.xlsx`, tối đa 10 MB.
- Cung cấp các API:

| Phương thức | Đường dẫn | Chức năng |
| --- | --- | --- |
| `POST` | `/translate-text` | Dịch văn bản |
| `POST` | `/documents/upload-url` | Tạo yêu cầu và URL tải tài liệu lên |
| `GET` | `/requests/{id}/status` | Lấy trạng thái yêu cầu dịch tài liệu |
| `GET` | `/requests/{id}/download-url` | Lấy URL tải kết quả |
| `GET` | `/history` | Lấy lịch sử dịch |

Ngôn ngữ đích hỗ trợ: `vi`, `en`, `ja`, `ko`, `zh`, `fr`, `de`, `es`. Dịch tài liệu yêu cầu chọn ngôn ngữ nguồn cụ thể.

### Giao diện mẫu

- Có các tab dịch văn bản, dịch tài liệu và lịch sử; hỗ trợ chọn/kéo thả tệp, kiểm tra định dạng và dung lượng.
- Kết quả dịch, tiến trình, tải xuống và lịch sử trên giao diện là dữ liệu mô phỏng, không phản ánh kết quả từ backend.

## 3. Công nghệ sử dụng

- **Ngôn ngữ:** Python, HTML, CSS, JavaScript.
- **Thư viện Python:** `boto3` (khai báo trong `backend/requirements.txt`).
- **Dịch vụ AWS được backend gọi:** AWS Lambda, Amazon Translate, Amazon S3, Amazon DynamoDB.
- API Gateway là định dạng sự kiện HTTP mà Lambda xử lý; cấu hình triển khai API Gateway không có trong repository.

## 4. Kiến trúc hệ thống

Lambda xử lý cả sự kiện HTTP từ API Gateway và sự kiện tải tệp lên S3. Dịch văn bản gọi Amazon Translate rồi ghi lịch sử vào DynamoDB. Dịch tài liệu gồm các bước: tạo yêu cầu và URL tải lên; sự kiện S3 khởi chạy job dịch; API truy vấn trạng thái và tạo URL tải kết quả. Kết quả tài liệu được ghi vào S3.

Giao diện web hiện chưa nối với luồng backend.

```mermaid
flowchart LR
    Web["Giao diện web mẫu<br/>(mô phỏng, chưa gọi API)"]
    Client["Ứng dụng gọi API"]
    APIGW["API Gateway"]
    Lambda["AWS Lambda<br/>lambda_handler"]
    S3["Amazon S3<br/>input/ và output/"]
    Translate["Amazon Translate"]
    DDB["Amazon DynamoDB<br/>TranslationHistory"]

    Client --> APIGW --> Lambda
    S3 -- "Sự kiện tải lên input/" --> Lambda
    Lambda --> Translate
    Lambda --> S3
    Lambda --> DDB
    Translate --> S3
```

## 5. Cấu trúc thư mục

```text
.
├── aws-setup/
│   ├── dynamodb-schema.md
│   ├── iam-policy.json
│   └── s3-cors.json
├── backend/
│   ├── lambda_function.py
│   ├── requirements.txt
│   ├── models/
│   ├── services/
│   └── utils/
├── frontend/
│   ├── app.js
│   ├── index.html
│   └── style.css
├── tests/
│   ├── event-api-text.json
│   └── event-s3-upload.json
├── .gitignore
├── CONTRACT.md
└── README.md
```

- `backend/lambda_function.py`: điểm vào Lambda, định tuyến API và sự kiện S3.
- `backend/models/`, `backend/services/`, `backend/utils/`: mô hình dữ liệu, xử lý nghiệp vụ/tích hợp AWS và tiện ích.
- `frontend/index.html`: giao diện mẫu, hiện chứa CSS và JavaScript nội tuyến. `app.js` và `style.css` là các tệp frontend riêng trong repository.
- `aws-setup/`: tài liệu schema DynamoDB, IAM policy mẫu và cấu hình CORS S3 mẫu.
- `tests/`: sự kiện JSON mẫu để thử Lambda; không phải bộ kiểm thử tự động.
- `CONTRACT.md`: quy ước và hợp đồng nội bộ của backend.

## 6. Cài đặt và chạy dự án

### Lấy mã nguồn và cài dependencies

```bash
git clone https://github.com/dwnngnn/aws-document-translator.git
cd aws-document-translator
python -m pip install -r backend/requirements.txt
```

### Chạy giao diện mẫu

```bash
python -m http.server 5500 --directory frontend
```

Mở `http://localhost:5500`. Giao diện hoạt động độc lập và dùng dữ liệu/kết quả mô phỏng, không gửi yêu cầu đến backend.

### Cấu hình backend trên AWS

Backend dùng handler `lambda_function.lambda_handler` trong thư mục `backend/`. Cấu hình các biến môi trường sau cho Lambda:

| Biến | Giá trị mặc định trong mã | Ý nghĩa |
| --- | --- | --- |
| `AWS_REGION` | `us-east-1` | Vùng AWS |
| `S3_BUCKET` | Chuỗi rỗng | Tên bucket lưu tài liệu |
| `DYNAMODB_TABLE` | `TranslationHistory` | Tên bảng lịch sử |
| `TRANSLATE_ROLE_ARN` | Chuỗi rỗng | ARN role Amazon Translate dùng để truy cập S3 |

Backend cần quyền AWS tương ứng và các tài nguyên S3, DynamoDB, Amazon Translate đã cấu hình. Nối Lambda với API Gateway cho các API ở mục Chức năng và cấu hình sự kiện S3 cho prefix `input/`; không cấu hình sự kiện cho `output/` để tránh kích hoạt lặp. Các tệp trong `aws-setup/` là mẫu tham khảo, không phải script tự tạo tài nguyên.

## 7. Kiểm thử

Repository không có bộ kiểm thử tự động hoặc lệnh test được cấu hình. `tests/event-api-text.json` và `tests/event-s3-upload.json` là hai payload mẫu cho sự kiện API và S3; có thể dùng làm sự kiện thử Lambda sau khi cấu hình môi trường AWS.

## 8. Thành viên

Repository hiện ghi nhận phân công:

| Thành viên | Phần được phân công |
| --- | --- |
| Ngân | README, frontend, `lambda_function.py`, `translation_result.py`, `orchestration_service.py` |
| Trâm | `translation_request.py`, `translate_service.py`, `event-s3-upload.json` |
| Trang | `document.py`, `storage_service.py`, `iam-policy.json` |
| Thư | `history_service.py`, `aws_config.py` |
| Cả nhóm | `requirements.txt` |
