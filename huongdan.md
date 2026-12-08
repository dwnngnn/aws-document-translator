# HƯỚNG DẪN TRIỂN KHAI AWS DOCUMENT TRANSLATOR TRÊN AWS ACADEMY LAB (NHÓM 4)

Tài liệu này hướng dẫn chi tiết từng bước triển khai hoàn chỉnh ứng dụng **AWS Document Translator** (Frontend + Backend Serverless) trên môi trường **AWS Academy Lab**, đã được cập nhật toàn bộ kinh nghiệm xử lý lỗi thực tế gặp phải trong quá trình triển khai của **Nhóm 4**.

---

## MỤC LỤC

1. [Tổng quan kiến trúc & Tài nguyên AWS cần dùng](#1-tổng-quan-kiến-trúc--tài-nguyên-aws-cần-dùng)
2. [Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường](#2-giai-đoạn-1-khởi-động-aws-academy-lab-và-kiểm-tra-môi-trường)
3. [Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu](#3-giai-đoạn-2-tạo-và-cấu-hình-s3-bucket-lưu-tài-liệu)
4. [Giai đoạn 3: Tạo (hoặc tạo lại) bảng DynamoDB](#4-giai-đoạn-3-tạo-hoặc-tạo-lại-bảng-dynamodb)
5. [Giai đoạn 4: Kiểm tra và lấy `LabRole` có sẵn của AWS Academy](#5-giai-đoạn-4-kiểm-tra-và-lấy-labrole-có-sẵn-của-aws-academy)
6. [Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda (Python 3.12)](#6-giai-đoạn-5-đóng-gói-backend--triển-khai-aws-lambda-python-312)
7. [Giai đoạn 6: Kiểm tra và cấu hình Amazon Translate](#7-giai-đoạn-6-kiểm-tra-và-cấu-hình-amazon-translate)
8. [Giai đoạn 7: Tạo API Gateway và kết nối Lambda](#8-giai-đoạn-7-tạo-api-gateway-và-kết-nối-lambda)
9. [Giai đoạn 8: Cấu hình và xác minh CORS](#9-giai-đoạn-8-cấu-hình-và-xác-minh-cors)
10. [Giai đoạn 9: Triển khai Frontend](#10-giai-đoạn-9-triển-khai-frontend)
11. [Giai đoạn 10: Kết nối Frontend với Backend](#11-giai-đoạn-10-kết-nối-frontend-với-backend)
12. [Giai đoạn 11: Kiểm thử toàn bộ ứng dụng](#12-giai-đoạn-11-kiểm-thử-toàn-bộ-ứng-dụng)
13. [Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo](#13-kiểm-tra-cloudwatch-logs-dọn-dẹp-tài-nguyên--chuẩn-bị-báo-cáo)
14. [Phụ lục: Bảng tổng hợp các lỗi phân quyền thực tế trên AWS Academy Lab](#14-phụ-lục-bảng-tổng-hợp-các-lỗi-phân-quyền-thực-tế-trên-aws-academy-lab)

---

## 1. Tổng quan kiến trúc & Tài nguyên AWS cần dùng

### 1.1. Sơ đồ kiến trúc triển khai

```mermaid
flowchart LR
    User["Trình duyệt người dùng"]
    S3Web["Amazon S3<br/>aws-doc-translator-web-nhom4<br/>(Static Website Hosting)"]
    APIGW["Amazon API Gateway<br/>aws-document-translator-http-api-nhom4<br/>(HTTP API)"]
    Lambda["AWS Lambda<br/>aws-document-translator-api-nhom4<br/>(Python 3.12)"]
    S3Doc["Amazon S3<br/>aws-doc-translator-docs-nhom4<br/>(input/ & output/)"]
    Translate["Amazon Translate<br/>(Sync Text & Batch Document)"]
    DDB["Amazon DynamoDB<br/>TranslationHistory"]
    CW["Amazon CloudWatch Logs"]

    User -- "1. Tải giao diện web" --> S3Web
    User -- "2. Gọi 5 API (HTTPS + CORS)" --> APIGW --> Lambda
    User -- "3. PUT tệp (Presigned URL)" --> S3Doc
    S3Doc -- "4. S3 Event (chỉ prefix input/)" --> Lambda
    Lambda -- "TranslateText / Start & Describe Job" --> Translate
    Lambda -- "Presigned URL / Head / List" --> S3Doc
    Lambda -- "Put / Get / Query / Update" --> DDB
    Translate -- "5. Đọc input/ và ghi output/" --> S3Doc
    User -- "6. GET tệp đã dịch (Presigned URL)" --> S3Doc
    Lambda --> CW
```

### 1.2. Các API Backend hiện có (`backend/lambda_function.py`)

| Phương thức | Đường dẫn | Chức năng |
| --- | --- | --- |
| `POST` | `/translate-text` | Dịch văn bản đồng bộ (tối đa 5.000 ký tự, hỗ trợ `auto`) |
| `POST` | `/documents/upload-url` | Tạo yêu cầu dịch tài liệu và cấp S3 Presigned PUT URL (bắt buộc chọn ngôn ngữ nguồn cụ thể) |
| `GET` | `/requests/{id}/status` | Kiểm tra & đồng bộ trạng thái batch job dịch tài liệu |
| `GET` | `/requests/{id}/download-url` | Cấp S3 Presigned GET URL để tải tài liệu đã dịch |
| `GET` | `/history` | Lấy lịch sử dịch của người dùng từ DynamoDB (theo header `X-User-Id`) |

### 1.3. Quy ước tên tài nguyên AWS (Nhóm 4)

| Dịch vụ AWS | Tên tài nguyên (Nhóm 4) | Thông số & ARN mẫu |
| --- | --- | --- |
| **AWS Account / Region** | `us-east-1` (N. Virginia) | Account ID ví dụ: `174741165015` *(thay bằng Account ID thực tế của phiên Lab bạn đang dùng)* |
| **Amazon S3 (Tài liệu)** | `aws-doc-translator-docs-nhom4` *(nếu bị trùng tên toàn cầu thì thêm hậu tố, VD: `aws-doc-translator-docs-nhom4-24133040`)* | Giữ **Block all public access = ON**, bật **CORS** |
| **Amazon DynamoDB** | `TranslationHistory` *(hoặc `TranslationHistory-nhom4` nếu cấu hình `DYNAMODB_TABLE` tương ứng)* | Partition key: `user_id` (`String`), Sort key: `request_id` (`String`) |
| **AWS IAM Role** | `LabRole` *(có sẵn trong AWS Academy Lab)* | ARN mẫu: `arn:aws:iam::174741165015:role/LabRole` |
| **AWS Lambda** | `aws-document-translator-api-nhom4` | Runtime **`Python 3.12`**, Handler `lambda_function.lambda_handler`, Timeout `30s`, RAM `256 MB` |
| **Amazon API Gateway** | `aws-document-translator-http-api-nhom4` | Loại **HTTP API**, nối 5 routes + bật CORS |
| **Amazon S3 (Frontend)** | `aws-doc-translator-web-nhom4` *(thêm hậu tố nếu trùng tên)* | Bật **Static Website Hosting** (`index.html`) |
| **CloudWatch Logs** | `/aws/lambda/aws-document-translator-api-nhom4` | Tự động tạo khi Lambda chạy lần đầu |

> **Cảnh báo quan trọng về môi trường AWS Academy Lab:**
> - **Bắt buộc dùng `AWS Academy Learner Lab`**: Qua kiểm chứng thực tế, bài Lab *Cloud Web Application Builder* bị chặn 4 quyền cốt lõi (`dynamodb:CreateTable`, `translate:TranslateText`, `apigateway:PUT`, và `iam:AttachRolePolicy` bị Explicit Deny). Hãy sử dụng **AWS Academy Learner Lab** (hoặc tài khoản có cấp đủ quyền S3, DynamoDB, Lambda, Amazon Translate, API Gateway).
> - **Region**: Luôn thống nhất **`us-east-1` (US East - N. Virginia)** cho mọi tài nguyên.
> - **Bảo mật**: Tuyệt đối không hardcode AWS Access Key / Secret Key vào source code frontend hoặc backend.

---

## 2. Giai đoạn 1: Khởi động AWS Academy Lab và kiểm tra môi trường

### Mục đích
Mở đúng phiên **AWS Academy Learner Lab**, ghi lại **Account ID**, xác nhận Region `us-east-1` và kiểm tra trước quyền truy cập các dịch vụ.

### Các bước thực hiện
1. Đăng nhập **AWS Academy** → mở khóa học → chọn **Modules** → mở **AWS Academy Learner Lab** *(tránh dùng Cloud Web Application Builder vì bị khóa DynamoDB, Translate và API Gateway)*.
2. Nhấn **Start Lab** và chờ chấm trạng thái **AWS** chuyển sang **xanh lá (green)**.
3. Nhấn vào chữ **AWS** để mở **AWS Management Console**.
4. Ở góc trên bên phải Console:
   - Đảm bảo Region là **`US East (N. Virginia) us-east-1`**.
   - Bấm vào tên tài khoản ở góc phải, sao chép **Account ID** (12 chữ số, ví dụ `174741165015`) ra Notepad.
5. Mở kiểm tra nhanh 5 dịch vụ: **S3**, **DynamoDB**, **IAM → Roles (`LabRole`)**, **Lambda**, **Amazon Translate**, **API Gateway**.

### Cách kiểm tra kết quả
- Đã có **Account ID** (12 chữ số) và đang ở Region `us-east-1`.
- Mở được các dịch vụ trên không báo `AccessDenied`.

### Lỗi thường gặp & cách khắc phục
- **Mở dịch vụ báo `AccessDenied` ngay lập tức**: Kiểm tra lại góc phải xem đã chọn đúng `us-east-1` chưa, và xác nhận đang ở **Learner Lab** chứ không phải Project Lab bị giới hạn dịch vụ.

---

## 3. Giai đoạn 2: Tạo và cấu hình S3 Bucket lưu tài liệu

### Mục đích
Tạo S3 Bucket riêng tư để lưu tệp người dùng tải lên (`input/`) và kết quả dịch (`output/`), đồng thời cấu hình S3 CORS cho trình duyệt upload/download trực tiếp bằng Presigned URL.

### Bước 2.1: Tạo S3 Bucket
1. Đường dẫn Console: **Services → S3 → Buckets → Create bucket**.
2. Nhập thông số:
   - **AWS Region**: `US East (N. Virginia) us-east-1`
   - **Bucket type**: `General purpose`
   - **Bucket name**: `aws-doc-translator-docs-nhom4` *(nếu báo tên đã tồn tại trên toàn cầu, đặt `aws-doc-translator-docs-nhom4-<4-so-cuoi-mssv>`)*
   - **Object Ownership**: `ACLs disabled (recommended)`
   - **Block Public Access**: **Giữ nguyên tích chọn `Block all public access`** *(tài liệu người dùng không được public)*.
3. Nhấn **Create bucket**.

### Bước 2.2: Cấu hình S3 CORS
1. Mở bucket `aws-doc-translator-docs-nhom4` → tab **Permissions**.
2. Cuộn xuống **Cross-origin resource sharing (CORS)** → nhấn **Edit**.
3. Dán JSON (khớp [aws-setup/s3-cors.json](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/s3-cors.json)):

```json
[
  {
    "AllowedHeaders": [
      "Content-Type"
    ],
    "AllowedMethods": [
      "PUT",
      "GET",
      "HEAD"
    ],
    "AllowedOrigins": [
      "http://localhost:3000",
      "http://127.0.0.1:3000",
      "http://localhost:5500",
      "http://127.0.0.1:5500"
    ],
    "ExposeHeaders": [
      "ETag"
    ],
    "MaxAgeSeconds": 3000
  }
]
```

> **Lưu ý:** Sau khi triển khai Frontend ở Giai đoạn 9, nhớ quay lại thêm URL website S3 (`http://aws-doc-translator-web-nhom4.s3-website-us-east-1.amazonaws.com`) vào `AllowedOrigins`.

4. Nhấn **Save changes**.

### Cách kiểm tra kết quả
- Bucket ở Region `us-east-1`, **Block all public access = On**, mục **CORS** lưu thành công.

### Lỗi thường gặp & cách khắc phục
- **Bucket with the same name already exists**: Thêm mã số sinh viên vào sau `-nhom4` và ghi nhớ tên bucket mới để nhập vào biến `S3_BUCKET` ở Giai đoạn 5.

---

## 4. Giai đoạn 3: Tạo (hoặc tạo lại) bảng DynamoDB

### Mục đích
Tạo bảng `TranslationHistory` lưu toàn bộ yêu cầu dịch văn bản, dịch tài liệu, trạng thái xử lý và kết quả (theo [aws-setup/dynamodb-schema.md](file:///c:/TaiLieu/Cloud/aws-document-translator/aws-setup/dynamodb-schema.md)).

### Bước 3.1: Kiểm tra Region và xóa bảng cũ (nếu cần tạo lại)
1. Kiểm tra góc trên bên phải AWS Console đang ở **`US East (N. Virginia) us-east-1`**.
2. Đường dẫn Console: **Services → DynamoDB → Tables**.
3. Nếu đã tạo bảng trước đó bị sai tên key hoặc kiểu dữ liệu:
   - Tích chọn bảng → nhấn **Delete** → nhập `confirm` → nhấn **Delete** và đợi khoảng 15–20 giây cho bảng biến mất hoàn toàn.

### Bước 3.2: Tạo mới bảng DynamoDB
1. Nhấn **Create table**.
2. Nhập chính xác các thông số (phân biệt chữ hoa/thường):
   - **Table name**: `TranslationHistory` *(hoặc `TranslationHistory-nhom4` — nếu đổi tên thì **bắt buộc** nhập đúng tên đó vào biến `DYNAMODB_TABLE` ở Giai đoạn 5)*
   - **Partition key**: `user_id` — kiểu **`String`**
   - **Sort key**: `request_id` — kiểu **`String`**
3. **Table settings**:
   - Chọn **`Default settings`** *(khuyên dùng trên AWS Academy Lab để tránh phát sinh quyền phụ không cần thiết; hoặc chọn **Customize settings → Capacity mode: On-demand**)*.
4. Nhấn **Create table** và chờ trạng thái chuyển từ `Creating` sang **`Active`**.

*(Tùy chọn tạo nhanh bằng AWS CLI trên CloudShell)*:
```bash
aws dynamodb create-table \
  --region us-east-1 \
  --table-name TranslationHistory \
  --attribute-definitions \
    AttributeName=user_id,AttributeType=S \
    AttributeName=request_id,AttributeType=S \
  --key-schema \
    AttributeName=user_id,KeyType=HASH \
    AttributeName=request_id,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST
```

### Cách kiểm tra kết quả
1. Bảng có trạng thái **`Active`**.
2. Vào bảng → tab **Overview**, xác nhận:
   - **Partition key**: `user_id (String)`
   - **Sort key**: `request_id (String)`
3. Nhấn **Explore table items** để xác nhận đọc được bảng bình thường.

### Lỗi thường gặp & cách khắc phục
- **Lỗi `User: arn:aws:sts::<ACCOUNT_ID>:assumed-role/voclabs/... is not authorized to perform: dynamodb:CreateTable`**:
  - Nguyên nhân: Bản Lab đang mở (ví dụ *Cloud Web Application Builder*) không cấp quyền tạo bảng DynamoDB cho tài khoản `voclabs` — đây **không phải lỗi thao tác** và **không thể dùng `LabRole` trên Console để tạo thay**.
  - Khắc phục: Chuyển sang **AWS Academy Learner Lab** (hoặc liên hệ giảng viên cấp môi trường có quyền `dynamodb:CreateTable`).
- **Lỗi `ResourceNotFoundException` khi Lambda gọi `PutItem`**:
  - Nguyên nhân: Chưa tạo bảng DynamoDB, hoặc tạo sai Region (`us-east-1`), hoặc sai tên bảng so với biến `DYNAMODB_TABLE` của Lambda.

---

## 5. Giai đoạn 4: Kiểm tra và lấy `LabRole` có sẵn của AWS Academy

### Mục đích
AWS Academy Lab đã tạo sẵn role **`LabRole`** và **khóa cứng quyền tạo/sửa IAM Role**. Ta dùng trực tiếp **`LabRole`** cho:
1. **Execution Role của AWS Lambda** (`aws-document-translator-api-nhom4`).
2. **`TRANSLATE_ROLE_ARN`** (Data Access Role cấp cho Amazon Translate đọc `input/*` và ghi `output/*` trên S3).

### Các bước thực hiện
1. Đường dẫn Console: **Services → IAM → Roles**.
2. Tìm và mở **`LabRole`**.
3. Tại mục **Summary**, sao chép chính xác **ARN** của `LabRole`:
   - Định dạng: `arn:aws:iam::<ACCOUNT_ID>:role/LabRole`
   - Ví dụ theo Account ID `174741165015`:
     `arn:aws:iam::174741165015:role/LabRole`
   *(Lưu lại ra Notepad để dùng ở Giai đoạn 5).*
4. Kiểm tra tab **Permissions**:
   - Bấm dấu **`+`** bên cạnh các policy (`VocLabPolicy1/2/3`...) để kiểm tra xem `LabRole` có chứa quyền `translate:*`, `dynamodb:*`, `s3:*` hay không.
5. Kiểm tra tab **Trust relationships**:
   - Xác nhận trong mảng `Service` có `"lambda.amazonaws.com"`, `"s3.amazonaws.com"`, `"apigateway.amazonaws.com"`, `"logs.amazonaws.com"`.
   - Kiểm tra xem có `"translate.amazonaws.com"` không *(cần cho batch job dịch tài liệu)*.

### Cách kiểm tra kết quả
- Đã sao chép đúng ARN: `arn:aws:iam::<ACCOUNT_ID>:role/LabRole`.
- Đã xác nhận `LabRole` có `"lambda.amazonaws.com"` trong Trust relationships.

### Lỗi thường gặp & cách khắc phục
- **Lỗi `Access denied for iam:AttachRolePolicy ... with an explicit deny` (cả SCP `Root` lẫn Identity-based policy)**:
  - Nguyên nhân: Hệ thống AWS Academy **khóa cứng hoàn toàn** không cho sinh viên tự gắn policy (như `TranslateFullAccess`) vào `LabRole`.
  - Khắc phục: **Không cần cố gắn thêm policy bằng tay**. Nếu `LabRole` của bài Lab hiện tại thiếu quyền `translate:TranslateText`, bắt buộc phải chuyển sang **AWS Academy Learner Lab** (nơi `LabRole` đã được cấp sẵn quyền Translate).

---

## 6. Giai đoạn 5: Đóng gói Backend & Triển khai AWS Lambda (Python 3.12)

### Mục đích
Đóng gói mã nguồn `backend/` thành `backend-deploy.zip` đúng cấu trúc import, triển khai lên AWS Lambda với **Python 3.12** và `LabRole`, cấu hình Environment Variables và gắn S3 Event Trigger chỉ cho prefix `input/`.

### Bước 5.1: Đóng gói `backend-deploy.zip` (trên máy tính cá nhân)

> **Lưu ý cấu trúc ZIP:** File `lambda_function.py` và 3 thư mục `models/`, `services/`, `utils/` phải nằm **ngay ở thư mục gốc của file ZIP**, KHÔNG nằm bên trong thư mục con `backend/`.

**Windows PowerShell** (chạy tại thư mục gốc dự án `aws-document-translator`):
```powershell
Remove-Item -Force -ErrorAction SilentlyContinue backend-deploy.zip
Compress-Archive -Path backend\lambda_function.py, backend\models, backend\services, backend\utils -DestinationPath backend-deploy.zip
```

**macOS / Linux:**
```bash
rm -f backend-deploy.zip
cd backend && zip -r ../backend-deploy.zip lambda_function.py models services utils -x "*/__pycache__/*" && cd ..
```

### Bước 5.2: Tạo AWS Lambda Function (`Python 3.12`)
1. Đường dẫn Console: **Services → Lambda → Functions → Create function**.
2. Chọn chế độ **`Author from scratch`** *(không chọn Use a blueprint hay Container image)*.
3. Nhập thông số:
   - **Function name**: `aws-document-translator-api-nhom4`
   - **Runtime**: chọn **`Python 3.12`** *(**KHÔNG** chọn `Python 3.15 (preview)` để đảm bảo ổn định và khớp [CONTRACT.md](file:///c:/TaiLieu/Cloud/aws-document-translator/CONTRACT.md))*.
   - **Architecture**: giữ mặc định **`x86_64`** *(trên giao diện Console mới mục này có thể ẩn trong Additional configurations, không cần chỉnh)*.
   - **Permissions** → bấm mở rộng dòng **`▸ Change default execution role`** (mặc định bị thu gọn):
     - Chọn **`Use an existing role`** *(bắt buộc — nếu để mặc định "Create a new role" sẽ bị lỗi `AccessDenied` trên Lab)*.
     - **Existing role**: chọn **`LabRole`**.
4. Nhấn **Create function**.

### Bước 5.3: Upload `backend-deploy.zip`
1. Trong trang hàm `aws-document-translator-api-nhom4` → tab **Code**.
2. Nhấn **Upload from** → **`.zip file`** → chọn `backend-deploy.zip` → nhấn **Save**.
3. Kiểm tra cây thư mục bên trái phải thấy ngay `lambda_function.py`, `models/`, `services/`, `utils/`.

### Bước 5.4: Cấu hình Handler, Timeout và Memory
1. Tab **Code** → cuộn xuống mục **Runtime settings → Edit**:
   - **Handler**: nhập chính xác **`lambda_function.lambda_handler`** → nhấn **Save**.
2. Tab **Configuration → General configuration → Edit**:
   - **Memory**: `256 MB`
   - **Timeout**: `0 min 30 sec`
   - Nhấn **Save**.

### Bước 5.5: Thiết lập Environment Variables
1. Tab **Configuration → Environment variables → Edit**.
2. Thêm đủ 4 biến sau *(không cần thêm `AWS_REGION` vì Lambda tự cung cấp theo vùng `us-east-1`)*:

| Key | Value |
| --- | --- |
| `S3_BUCKET` | `aws-doc-translator-docs-nhom4` *(đúng tên bucket đã tạo ở Giai đoạn 2)* |
| `DYNAMODB_TABLE` | `TranslationHistory` *(hoặc `TranslationHistory-nhom4` nếu bạn đặt tên bảng có `-nhom4`)* |
| `TRANSLATE_ROLE_ARN` | `arn:aws:iam::<ACCOUNT_ID>:role/LabRole` *(VD: `arn:aws:iam::174741165015:role/LabRole`)* |
| `CORS_ORIGIN` | `*` |

3. Nhấn **Save**.

### Bước 5.6: Cấu hình S3 Event Trigger (chỉ cho prefix `input/`)
1. Ở sơ đồ **Function overview** → nhấn **+ Add trigger**.
2. Chọn **S3** và nhập:
   - **Bucket**: `aws-doc-translator-docs-nhom4`
   - **Event types**: `All object create events`
   - **Prefix**: **`input/`** *(BẮT BUỘC nhập đúng `input/` để tránh vòng lặp vô hạn khi Translate ghi tệp vào `output/`)*
   - **Suffix**: để trống
   - Tích chọn ô xác nhận **Recursive invocation**.
3. Nhấn **Add**.

### Bước 5.7: Kiểm thử Lambda trực tiếp trên Console
1. Chuyển sang tab **Test** → tạo event tên `test-translate-text`.
2. Dán nội dung file [tests/event-api-text.json](file:///c:/TaiLieu/Cloud/aws-document-translator/tests/event-api-text.json) → nhấn **Test**.
3. Kết quả thành công:
   - `statusCode: 200`
   - `body` có `"success": true` và bản dịch tiếng Việt thật trong `"translated_text"`.
   - Kiểm tra **DynamoDB → Tables → `TranslationHistory` → Explore table items** thấy có 1 bản ghi mới.

### Lỗi thường gặp & cách khắc phục (cách đọc đúng Log khi gặp `statusCode: 500`)
- **Nhận `statusCode: 500` với `"message": "Lỗi hệ thống, vui lòng thử lại sau"`**:
  - Ô JSON đó là **Response** (code cố tình ẩn lỗi chi tiết để bảo mật). Để xem lỗi thật, kéo xuống ngay bên dưới mở khung **`Log output`** (hoặc vào tab **Monitor → View CloudWatch logs → Log stream mới nhất**).
- **Trong Log thấy `AccessDeniedException ... assumed-role/LabRole/aws-document-translator-api-nhom4 is not authorized to perform: translate:TranslateText`**:
  - Nguyên nhân: `LabRole` của bài Lab hiện tại không được cấp quyền Amazon Translate (và cũng không thể tự gắn thêm policy do Explicit Deny).
  - Khắc phục: Chuyển sang **AWS Academy Learner Lab** có cấp quyền Amazon Translate.
- **Trong Log thấy `ResourceNotFoundException ... PutItem: Requested resource not found`**:
  - Nguyên nhân: Bảng DynamoDB chưa được tạo ở Giai đoạn 3 hoặc tên bảng không khớp biến `DYNAMODB_TABLE`.
- **Lỗi `Unable to import module 'lambda_function'`**:
  - Do nén sai cấu trúc ZIP (chứa thư mục `backend/` bọc ngoài) → nén lại đúng lệnh ở Bước 5.1.

---

## 7. Giai đoạn 6: Kiểm tra và cấu hình Amazon Translate

### Mục đích
Xác nhận môi trường Lab gọi được cả `TranslateText` (ngôn ngữ cụ thể & `auto`) lẫn `StartTextTranslationJob` (dịch tài liệu batch).

### Các bước kiểm tra
1. Trong **Lambda → tab Test**, thử đổi `"source_language": "en"` thành `"source_language": "auto"` rồi bấm **Test**.
   - Nếu trả `statusCode: 200`: `LabRole` đã có đủ cả `translate:TranslateText` và `comprehend:DetectDominantLanguage`.
   - Nếu báo `AccessDenied` ở `comprehend:DetectDominantLanguage`: khi dùng tab Dịch văn bản, chọn ngôn ngữ nguồn cụ thể thay vì `auto`.
2. Mở **Services → Amazon Translate → Batch translation**: nơi đây sẽ hiển thị danh sách các job `doc-translate-...` khi bạn kiểm thử upload tài liệu ở Giai đoạn 11.

---

## 8. Giai đoạn 7: Tạo API Gateway và kết nối Lambda

### Mục đích
Tạo HTTP API công khai (HTTPS) để trình duyệt gọi vào 5 API của hàm Lambda `aws-document-translator-api-nhom4`.

### Bước 7.1: Tạo HTTP API
1. Đường dẫn Console: **Services → API Gateway → Create API**.
2. Ở mục **HTTP API**, nhấn **Build**.
3. **Bước 1 (Integrations)**:
   - Nhấn **Add integration** → **Lambda** → chọn `aws-document-translator-api-nhom4` (`us-east-1`).
   - **API name**: `aws-document-translator-http-api-nhom4`.
   - Nhấn **Next**.
4. **Bước 2 (Configure routes)**: Thêm đủ **5 routes** trỏ về `aws-document-translator-api-nhom4`:
   - `POST` — `/translate-text`
   - `POST` — `/documents/upload-url`
   - `GET` — `/requests/{id}/status`
   - `GET` — `/requests/{id}/download-url`
   - `GET` — `/history`
   - Nhấn **Next**.
5. **Bước 3 (Stages)**:
   - **Stage name**: `$default` (hoặc `dev`), bật **Auto-deploy = Enabled**.
   - Nhấn **Next** → **Create**.

### Bước 7.2: Lấy Invoke URL và kiểm thử API
1. Vào **Stages → `$default`** → sao chép **Invoke URL** (ví dụ `https://abc123xyz.execute-api.us-east-1.amazonaws.com`, **không có dấu `/` ở cuối**).
2. Test nhanh bằng PowerShell:
```powershell
Invoke-RestMethod -Method Get -Uri "<INVOKE_URL>/history" -Headers @{ "X-User-Id" = "nhom4-test" }

$body = @{ text = "Hello AWS Cloud"; source_language = "en"; target_language = "vi" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "<INVOKE_URL>/translate-text" -ContentType "application/json" -Headers @{ "X-User-Id" = "nhom4-test" } -Body $body
```

### Lỗi thường gặp & cách khắc phục
- **Lỗi `Action: apigateway:PUT on resource: arn:aws:apigateway:us-east-1::/apis — no identity-based policy allows the action`**:
  - Nguyên nhân: Tài khoản `voclabs` trên bài Lab *Cloud Web Application Builder* bị chặn quyền tạo HTTP API trong API Gateway.
  - Khắc phục: Chuyển sang **AWS Academy Learner Lab** (môi trường có cấp quyền API Gateway).
- **HTTP 404 `{"message": "Not Found"}`**: Kiểm tra lại chính tả 5 routes hoặc thiếu tên stage `/dev` trong URL.

---

## 9. Giai đoạn 8: Cấu hình và xác minh CORS

### Mục đích
Cho phép trình duyệt gửi request kèm header `Content-Type`, `Authorization`, `X-User-Id` tới API Gateway và `PUT`/`GET` tới S3 Bucket mà không bị chặn CORS.

### Bước 8.1: CORS trên API Gateway
1. Mở **`aws-document-translator-http-api-nhom4` → Develop → CORS → Configure**.
2. Cấu hình:
   - **Access-Control-Allow-Origin**: `*` *(hoặc điền URL cụ thể của frontend)*
   - **Access-Control-Allow-Headers**: `content-type`, `authorization`, `x-user-id`
   - **Access-Control-Allow-Methods**: `GET`, `POST`, `PUT`, `OPTIONS`
   - **Access-Control-Max-Age**: `300`
3. Nhấn **Save**.

### Bước 8.2: Kiểm tra preflight `OPTIONS`
```powershell
Invoke-WebRequest -Method Options -Uri "<INVOKE_URL>/translate-text" -Headers @{
  "Origin" = "http://localhost:5500"
  "Access-Control-Request-Method" = "POST"
  "Access-Control-Request-Headers" = "content-type,x-user-id"
} | Select-Object StatusCode, Headers
```
- Kết quả mong đợi: `StatusCode: 200` hoặc `204` và có `Access-Control-Allow-Origin`, `Access-Control-Allow-Headers`.

---

## 10. Giai đoạn 9: Triển khai Frontend

### Phương án 1 (Khuyên dùng): S3 Static Website Hosting
1. **Services → S3 → Create bucket**:
   - **Region**: `us-east-1`
   - **Bucket name**: `aws-doc-translator-web-nhom4` *(thêm hậu tố nếu trùng tên)*
   - **Block Public Access**: **Bỏ tích** `Block all public access` và tích xác nhận bên dưới *(chỉ public cho bucket web frontend, không public bucket tài liệu)*.
   - Nhấn **Create bucket**.
2. Mở bucket `aws-doc-translator-web-nhom4` → tab **Properties → Static website hosting → Edit**:
   - Chọn **Enable** → **Host a static website** → **Index document**: `index.html`, **Error document**: `index.html` → **Save changes**.
   - Sao chép **Bucket website endpoint** (VD: `http://aws-doc-translator-web-nhom4.s3-website-us-east-1.amazonaws.com`).
3. Tab **Permissions → Bucket policy → Edit** (thay `aws-doc-translator-web-nhom4` nếu bạn thêm hậu tố):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadFrontendNhom4",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::aws-doc-translator-web-nhom4/*"
    }
  ]
}
```
Nhấn **Save changes**.

### Phương án 2 (Dự phòng nếu Lab chặn Public Bucket Policy)
Chạy frontend cục bộ trên máy cá nhân và kết nối thẳng vào API Gateway AWS thật:
```powershell
python -m http.server 5500 --directory frontend
```
Truy cập `http://localhost:5500`.

---

## 11. Giai đoạn 10: Kết nối Frontend với Backend

### Bước 10.1: Cập nhật `API_BASE_URL`
Mở [frontend/config.js](file:///c:/TaiLieu/Cloud/aws-document-translator/frontend/config.js) và điền **Invoke URL** từ Giai đoạn 7 (không có dấu `/` ở cuối):

```javascript
window.APP_CONFIG = Object.freeze({
  API_BASE_URL: "https://<api-id>.execute-api.us-east-1.amazonaws.com",
  // ... giữ nguyên các cấu hình còn lại
});
```

### Bước 10.2: Upload Frontend lên S3
1. Mở bucket `aws-doc-translator-web-nhom4` → tab **Objects → Upload**.
2. Tải lên đủ 5 tệp trong `frontend/`: `index.html`, `style.css`, `config.js`, `api.js`, `app.js`.
3. Nhấn **Upload**.

### Bước 10.3: Cập nhật S3 CORS của Bucket tài liệu
1. Quay lại **`aws-doc-translator-docs-nhom4` → Permissions → CORS → Edit**.
2. Thêm URL website S3 (`http://aws-doc-translator-web-nhom4.s3-website-us-east-1.amazonaws.com`) vào mảng `AllowedOrigins` → **Save changes**.

### Cách kiểm tra kết quả
- Mở trang web, bật **DevTools (F12) → Network & Console**: tải đủ 5 file (HTTP 200), gọi `GET /history` trả HTTP 200, không có lỗi đỏ CORS.

---

## 12. Giai đoạn 11: Kiểm thử toàn bộ ứng dụng

| STT | Chức năng | Thao tác kiểm thử | Kết quả mong đợi |
| --- | --- | --- | --- |
| 1 | **Dịch văn bản** | Tab *Dịch văn bản*: `Tiếng Anh → Tiếng Việt`, nhập câu tiếng Anh, bấm **Dịch văn bản** | Hiện loading, hiển thị bản dịch thật từ Amazon Translate, bật nút **Sao chép**, thống kê *Từ đã dịch* tăng |
| 2 | **Dịch văn bản (`auto`)** | Chọn nguồn `Tự động nhận diện`, nhập tiếng Anh/Nhật, bấm **Dịch văn bản** | Dịch đúng (hoặc hiện thông báo lỗi rõ nếu Lab không cấp quyền Comprehend) |
| 3 | **Upload & Dịch tài liệu** | Tab *Dịch tài liệu*: chọn `Tiếng Việt → Tiếng Anh` *(đã loại bỏ `auto`)*, chọn tệp `.txt` hoặc `.docx` nhỏ (< 1 MB), bấm **Tải lên và dịch** | Thanh tiến trình upload S3 chạy đến 100%, trạng thái chuyển dần `Chờ tải lên` → `Đã tải lên` → `Đã gửi dịch` → `Đang dịch` → `Hoàn tất` *(batch job mất khoảng 2–5 phút)* |
| 4 | **Tải tài liệu đã dịch** | Khi trạng thái `Hoàn tất`, bấm **Tải bản dịch** | Tải về tệp thật (`en.<tên-tệp>`) chứa nội dung đã dịch |
| 5 | **Lịch sử dịch (DynamoDB)** | Chuyển sang tab *Lịch sử dịch*, bấm **F5** tải lại trang | Lịch sử vẫn giữ nguyên từ DynamoDB; nút **Tải xuống** hoạt động cho cả Văn bản lẫn Tài liệu |
| 6 | **Xử lý lỗi & dữ liệu sai** | Thử gửi văn bản rỗng, chọn nguồn = đích, chọn tệp `.pdf` hoặc tệp > 10 MB | Hiển thị thông báo lỗi tiếng Việt rõ ràng, không gửi request thừa, giao diện không bị treo |

---

## 13. Kiểm tra CloudWatch Logs, Dọn dẹp tài nguyên & Chuẩn bị báo cáo

### 13.1. Kiểm tra CloudWatch Logs
- Đường dẫn: **Services → CloudWatch → Logs → Log groups → `/aws/lambda/aws-document-translator-api-nhom4`**.
- Mở **Log stream** mới nhất để xem log từng request, sự kiện S3 trigger và traceback lỗi nếu có.

### 13.2. Dọn dẹp tài nguyên sau khi báo cáo (nếu cần)
1. **Empty** rồi **Delete** 2 S3 Bucket: `aws-doc-translator-docs-nhom4` và `aws-doc-translator-web-nhom4`.
2. Xóa API `aws-document-translator-http-api-nhom4` trong **API Gateway**.
3. Xóa hàm `aws-document-translator-api-nhom4` trong **Lambda**.
4. Xóa bảng `TranslationHistory` trong **DynamoDB**.
5. Xóa Log Group `/aws/lambda/aws-document-translator-api-nhom4` trong **CloudWatch**.
*(Không xóa `LabRole` mặc định của AWS Academy).*

### 13.3. Gợi ý nội dung báo cáo & thuyết trình đồ án (Nhóm 4)
- **Kiến trúc Serverless**: Trình bày sơ đồ ở Mục 1.1; giải thích cơ chế **Presigned URL** (tránh giới hạn payload của API Gateway/Lambda) và **S3 Event Trigger** chỉ trên `input/` (tránh vòng lặp vô hạn với `output/`).
- **Thiết kế DynamoDB**: Khóa chính `(user_id, request_id)` cho phép `Query` lịch sử theo người dùng hiệu quả mà không cần `Scan`.
- **An toàn & Thực tế triển khai**: Không hardcode AWS credentials, tách riêng bucket web (public) và bucket tài liệu (private), cấu hình CORS chặt chẽ, và nêu rõ các giới hạn IAM/SCP thực tế trên môi trường AWS Academy Lab ở Mục 14.

---

## 14. Phụ lục: Bảng tổng hợp các lỗi phân quyền thực tế trên AWS Academy Lab

Khi triển khai thử nghiệm trên bài Lab **Cloud Web Application Builder** (Account ID: `174741165015`, Region: `us-east-1`), Nhóm 4 đã ghi nhận thực tế **5 lỗi phân quyền** sau (là bằng chứng rõ ràng cho thấy cần sử dụng **AWS Academy Learner Lab**):

| STT | Giai đoạn | Dịch vụ | Principal | Lỗi thực tế ghi nhận | Kết luận |
| --- | --- | --- | --- | --- | --- |
| 1 | Giai đoạn 3 | **DynamoDB** | `voclabs` | `dynamodb:CreateTable` — `AccessDenied` (`no identity-based policy allows...`) | Tài khoản Lab không được cấp quyền tạo bảng DynamoDB |
| 2 | Giai đoạn 4 | **IAM** | `voclabs` | `iam:AttachRolePolicy` trên `role/LabRole` — **Explicit deny** (từ SCP `Root` và Identity-based policy) | AWS Academy khóa cứng không cho tự gắn thêm policy vào `LabRole` |
| 3 | Giai đoạn 5 | **Amazon Translate** | `LabRole` (`aws-document-translator-api-nhom4`) | `translate:TranslateText` — `AccessDeniedException` | `LabRole` của bản Lab này không có quyền gọi Amazon Translate |
| 4 | Giai đoạn 5 | **DynamoDB** | `LabRole` (`aws-document-translator-api-nhom4`) | `PutItem` — `ResourceNotFoundException` | Hệ quả của lỗi #1 do bảng `TranslationHistory` chưa được tạo |
| 5 | Giai đoạn 7 | **API Gateway** | `voclabs` | `apigateway:PUT` trên `/apis` — `AccessDenied` | Tài khoản Lab không được cấp quyền tạo HTTP API |

- **Các thành phần đã chạy thành công trên Lab thử nghiệm**: S3 Bucket + CORS, đóng gói ZIP và triển khai AWS Lambda `aws-document-translator-api-nhom4` (Python 3.12), định tuyến `lambda_function.lambda_handler` và ghi CloudWatch Logs.
