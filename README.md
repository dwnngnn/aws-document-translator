# AWS Document Translator

## 1. Giới thiệu

AWS Document Translator là dự án dịch văn bản và tài liệu theo kiến trúc **Multi-Cloud / Hybrid Serverless (AWS + Azure AI)**, gồm backend Python chạy trên AWS Lambda và giao diện web triển khai trên Amazon S3 Static Website Hosting. Do môi trường AWS Academy Lab giới hạn quyền gọi Amazon Translate, backend sử dụng **Azure AI Translator REST API** (Region `eastasia`) cho tác vụ dịch thuật (hỗ trợ **15 ngôn ngữ** + tự động nhận diện `auto`), trong khi toàn bộ hạ tầng Serverless còn lại gồm **Amazon S3** (lưu tài liệu `input/` & `output/`), **Amazon DynamoDB** (lưu lịch sử), **AWS Lambda** và **Amazon API Gateway** vẫn triển khai trên AWS.

## 2. Chức năng

### Backend

- Dịch văn bản đồng bộ qua **Azure AI Translator REST API**; hỗ trợ nhận diện ngôn ngữ tự động (`auto`) và giới hạn 5.000 ký tự.
- Tạo yêu cầu dịch tài liệu, cấp S3 Presigned PUT URL để tải tệp lên `input/`. Khi nhận sự kiện S3 trên prefix `input/`, Lambda đọc tệp, gửi dịch qua **Azure AI Translator**, ghi tệp kết quả vào `output/` và cập nhật trạng thái trong DynamoDB.
- Kiểm tra trạng thái yêu cầu dịch tài liệu, cấp S3 Presigned GET URL tải kết quả và lưu lịch sử theo người dùng.
- Hỗ trợ tệp `.txt`, `.docx`, tối đa 10 MB.
- Cung cấp các API:

| Phương thức | Đường dẫn | Chức năng |
| --- | --- | --- |
| `POST` | `/translate-text` | Dịch văn bản |
| `POST` | `/documents/upload-url` | Tạo yêu cầu và URL tải tài liệu lên (hỗ trợ `auto` hoặc ngôn ngữ nguồn cụ thể) |
| `GET` | `/requests/{id}/status` | Lấy trạng thái yêu cầu dịch tài liệu |
| `GET` | `/requests/{id}/download-url` | Lấy URL tải kết quả |
| `GET` | `/history` | Lấy lịch sử dịch |

Ngôn ngữ đích hỗ trợ (15 ngôn ngữ): `vi`, `en`, `ja`, `ko`, `zh`, `fr`, `de`, `es`, `th`, `id`, `ru`, `it`, `pt`, `ar`, `hi`. Cả dịch văn bản và dịch tài liệu đều hỗ trợ chế độ nhận diện ngôn ngữ tự động (`auto`) của Azure AI Translator hoặc chọn ngôn ngữ nguồn cụ thể.

### Giao diện web (Frontend)

- Có 3 tab: **Dịch văn bản**, **Dịch tài liệu** và **Lịch sử dịch**; hỗ trợ chọn/kéo thả tệp `.txt`/`.docx`, kiểm tra định dạng và dung lượng (tối đa 10 MB).
- Kết nối trực tiếp với Backend qua API Gateway (`frontend/config.js` & `frontend/api.js`), upload/download tài liệu trực tiếp qua S3 Presigned URL và hiển thị thống kê + lịch sử thực từ DynamoDB.

## 3. Công nghệ sử dụng

- **Ngôn ngữ:** Python 3.12, HTML, CSS, JavaScript.
- **Thư viện Python:** `boto3` (khai báo trong `backend/requirements.txt`) và thư viện chuẩn `urllib.request` để gọi Azure AI Translator REST API.
- **Hạ tầng AWS:** AWS Lambda, Amazon S3, Amazon DynamoDB, Amazon API Gateway (HTTP API), Amazon CloudWatch Logs.
- **Dịch vụ AI (Azure):** Azure AI Translator (`eastasia` — Text & Document Translation REST API).

## 4. Kiến trúc hệ thống

Lambda xử lý cả sự kiện HTTP từ API Gateway và sự kiện tải tệp lên S3 (`input/`). Dịch văn bản gọi **Azure AI Translator REST API** qua HTTPS rồi ghi lịch sử vào DynamoDB. Dịch tài liệu gồm các bước: tạo yêu cầu và S3 Presigned PUT URL; sự kiện S3 (`input/`) kích hoạt Lambda đọc tệp từ `input/`, gửi dịch qua Azure AI Translator, ghi tệp kết quả vào `output/` và cập nhật trạng thái `COMPLETED` trong DynamoDB; API truy vấn trạng thái và tạo S3 Presigned GET URL tải kết quả.

```mermaid
flowchart LR
    Client["Trình duyệt / Ứng dụng gọi API"]
    APIGW["Amazon API Gateway"]
    Lambda["AWS Lambda<br/>lambda_handler"]
    S3["Amazon S3<br/>input/ và output/"]
    AzureTranslate["Azure AI Translator<br/>(Text & Document API - eastasia)"]
    DDB["Amazon DynamoDB<br/>TranslationHistory"]

    Client --> APIGW --> Lambda
    Client -- "PUT/GET (Presigned URL)" --> S3
    S3 -- "Sự kiện tải lên input/" --> Lambda
    Lambda -- "HTTPS REST API (Text & Document)" --> AzureTranslate
    Lambda -- "Đọc input/ & Ghi output/" --> S3
    Lambda --> DDB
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
│   ├── api.js
│   ├── app.js
│   ├── config.js
│   ├── index.html
│   └── style.css
├── tests/
│   ├── event-api-text.json
│   └── event-s3-upload.json
├── .gitignore
├── CONTRACT.md
├── huongdan.md
└── README.md
```

- `backend/lambda_function.py`: điểm vào Lambda, định tuyến 5 API và sự kiện S3 (`input/`).
- `backend/models/`, `backend/services/`, `backend/utils/`: mô hình dữ liệu, xử lý nghiệp vụ/tích hợp AWS & Azure AI Translator và tiện ích.
- `frontend/`: giao diện web đầy đủ (`index.html`, `style.css`, `config.js` chứa `API_BASE_URL`, `api.js` gọi API Gateway & S3 Presigned URL, `app.js` xử lý giao diện).
- `aws-setup/`: tài liệu schema DynamoDB, IAM policy mẫu và cấu hình CORS S3 mẫu.
- `tests/`: sự kiện JSON mẫu để thử Lambda trên AWS Console.
- `huongdan.md`: hướng dẫn triển khai chi tiết từng bước trên AWS Academy Lab kèm xử lý lỗi thực tế.
- `CONTRACT.md`: quy ước và hợp đồng nội bộ của backend.

## 6. Cài đặt và chạy dự án

### Lấy mã nguồn và cài dependencies

```bash
git clone https://github.com/dwnngnn/aws-document-translator.git
cd aws-document-translator
python -m pip install -r backend/requirements.txt
```

### Chạy giao diện cục bộ (hoặc triển khai lên S3 Static Website Hosting)

Cập nhật `API_BASE_URL` trong `frontend/config.js` theo Invoke URL của API Gateway, sau đó chạy máy chủ tĩnh cục bộ:

```bash
python -m http.server 5500 --directory frontend
```

Mở `http://localhost:5500` (hoặc upload 5 file trong `frontend/` lên S3 Static Website Hosting theo [huongdan.md](file:///c:/TaiLieu/Cloud/aws-document-translator/huongdan.md)).

### Cấu hình backend trên AWS

Backend dùng handler `lambda_function.lambda_handler` trong thư mục `backend/`. Cấu hình các biến môi trường sau trong **AWS Lambda → Configuration → Environment variables** *(chi tiết từng bước triển khai và xử lý lỗi xem tại [huongdan.md](file:///c:/TaiLieu/Cloud/aws-document-translator/huongdan.md))*:

| Biến | Giá trị mẫu / cần thay đổi | Ý nghĩa |
| --- | --- | --- |
| `S3_BUCKET` | `<DOCS_BUCKET>` *(VD: `aws-doc-translator-n4`)* | Tên S3 bucket **Private** lưu tài liệu (`input/` & `output/`) — không điền tên bucket Web |
| `DYNAMODB_TABLE` | `TranslationHistory` | Tên bảng DynamoDB lưu lịch sử dịch |
| `CORS_ORIGIN` | `*` | Origin được phép gọi API từ trình duyệt |
| `AZURE_TRANSLATOR_KEY` | `<AZURE_TRANSLATOR_KEY>` | Khóa API Azure AI Translator *(chỉ cấu hình trong Lambda Environment Variables, không commit lên GitHub public)* |
| `AZURE_TRANSLATOR_REGION` | `eastasia` | Region tài nguyên Azure AI Translator (`Ocp-Apim-Subscription-Region`) |
| `AZURE_TEXT_ENDPOINT` | `https://api.cognitive.microsofttranslator.com/` | Endpoint Text Translation của Azure AI Translator |
| `AZURE_DOC_ENDPOINT` | `https://aws-document-translator-api-n4.cognitiveservices.azure.com/` | Endpoint Document Translation của Azure AI Translator |

Backend sử dụng `LabRole` (AWS Academy Lab) làm Execution Role cho Lambda với quyền truy cập S3, DynamoDB và CloudWatch Logs (không cần quyền Amazon Translate hay `TRANSLATE_ROLE_ARN`). Nối Lambda với API Gateway cho 5 routes ở mục Chức năng và cấu hình sự kiện S3 chỉ cho prefix `input/`; không cấu hình sự kiện cho `output/` để tránh kích hoạt lặp. Các tệp trong `aws-setup/` là mẫu tham khảo, không phải script tự tạo tài nguyên.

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
