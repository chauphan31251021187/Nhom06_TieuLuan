"""Các hàm dùng chung của nhóm.
Module tập hợp các hàm phục vụ thu thập, làm sạch,
kiểm tra và ghi nhật ký dữ liệu."""

# Nhập thư viện
import time
import requests
import pandas as pd
from bs4 import BeautifulSoup


# =============== Hàm số 1 ===============
def fetch_html(url, timeout=30, delay=2):
    """Thu thập nội dung HTML từ một URL.
    Người viết: Nguyễn Như Quân

    Parameters
    ----------
    url : str
        Đường dẫn website cần thu thập.
    timeout : int or float, default=30
        Thời gian chờ kết nối hoặc phản hồi, tính bằng giây.
    delay : int or float, default=2
        Khoảng nghỉ trước khi gửi yêu cầu, tính bằng giây.

    Returns
    -------
    bytes
        Nội dung HTML nhận được từ website.


    Raises
    ------
    RuntimeError
        Nếu quá trình gửi yêu cầu HTTP thất bại.
    ValueError
        Nếu nội dung phản hồi không phải HTML.
    """
    time.sleep(delay)

    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Không thể thu thập dữ liệu từ {url}: {error}"
        ) from error

    content_type = response.headers.get("Content-Type", "")

    if "text/html" not in content_type.lower():
        raise ValueError("Nội dung phản hồi không phải HTML.")

    return response.content


# =============== Hàm số 2 ===============
def extract_holiday_table(html, year):
    """Trích xuất bảng lịch nghỉ lễ liên bang Mỹ theo năm từ HTML của OPM.
    Người viết: Nguyễn Như Quân

    Parameters
    ----------
    html : bytes or str
        Nội dung HTML của trang lịch nghỉ lễ.
    year : int
        Năm cần thu thập.

    Returns
    -------
    pandas.DataFrame
        Bảng ngày lễ gồm holiday_date_raw, holiday_name
        và holiday_date.

    Raises
    ------
    ValueError
        Nếu không tìm thấy đúng một bảng phù hợp,
        cấu trúc hàng không hợp lệ hoặc ngày bị lỗi.
        Ngoài ra, lỗi được phát sinh nếu dữ liệu thiếu,
        tên ngày lễ trống hoặc ngày lễ bị trùng.
    """
    # Bước 1: Phân tích cấu trúc HTML
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")

    # Bước 2: Tìm bảng theo năm
    target_caption = f"{year} Holiday Schedule"
    matching_tables = []

    for table in tables:
        caption = table.find("caption")

        if caption is not None:
            caption_text = caption.get_text(strip=True)

            if caption_text == target_caption:
                matching_tables.append(table)

    if len(matching_tables) != 1:
        raise ValueError(
            f"Không tìm thấy đúng một bảng lịch năm {year}."
        )

    holiday_table = matching_tables[0]

    # Bước 3: Trích xuất từng bản ghi
    holiday_records = []

    for row in holiday_table.find_all("tr"):
        cells = row.find_all(["th", "td"])
        values = []

        for cell in cells:
            values.append(cell.get_text(" ", strip=True))

        if not values or values == ["Date", "Holiday"]:
            continue

        if len(values) != 2:
            raise ValueError(
                "Cấu trúc hàng HTML không đúng dự kiến."
            )

        record = {
            "holiday_date_raw": values[0],
            "holiday_name": values[1]
        }

        holiday_records.append(record)

    if not holiday_records:
        raise ValueError("Không trích xuất được bản ghi ngày lễ.")

    # Bước 4: Tạo DataFrame
    df = pd.DataFrame(holiday_records)

    # Bước 5: Chuẩn hóa ngày
    date_text = (
        df["holiday_date_raw"]
        .str.split(",", n=1).str[1]
        .str.replace("*", "", regex=False)
        .str.strip()
    )

    date_with_year = date_text + f" {year}"

    df["holiday_date"] = pd.to_datetime(
        date_with_year,
        format="%B %d %Y",
        errors="raise"
    )

    # Bước 6: Kiểm tra dữ liệu cơ bản
    if df.isna().any().any():
        raise ValueError("Bảng ngày lễ có giá trị thiếu.")

    if df["holiday_name"].str.strip().eq("").any():
        raise ValueError("Bảng có tên ngày lễ bị bỏ trống.")

    if not df["holiday_date"].is_unique:
        raise ValueError("Ngày lễ không duy nhất.")

    return df


# =============== Hàm số 3 ===============
def remove_missing_core_rows(df):
    """Loại bỏ các dòng thiếu thông tin cốt lõi để nhận diện dòng hàng.
    Người viết: Phan Bảo Châu

    Parameters
    ----------
    df : pandas.DataFrame
        Bảng dữ liệu đầu vào cần kiểm tra giá trị thiếu.

    Returns
    -------
    pandas.DataFrame
        Bảng dữ liệu đã loại bỏ các dòng thiếu thông tin
        trong những cột bắt buộc.
    """
    required = [
        "CustomerID", "Transaction_ID", "Transaction_Date",
        "Product_SKU", "Quantity", "Avg_Price"
    ]

    result = df.copy()

    for col in required:
        result[col] = result[col].replace(r"^\s*$", pd.NA, regex=True)

    return result.dropna(subset=required).copy()


# =============== Hàm số 4 ===============
def standardize_types(df):
    """Chuẩn hóa kiểu dữ liệu ngày, biến số và khoảng trắng trong chuỗi.
    Người viết: Phan Bảo Châu

    Parameters
    ----------
    df : pandas.DataFrame
        Bảng dữ liệu đầu vào cần chuẩn hóa.

    Returns
    -------
    pandas.DataFrame
        Bảng dữ liệu sau khi chuẩn hóa kiểu dữ liệu
        và xử lý khoảng trắng trong các cột chuỗi.
    """
    result = df.copy()

    for col in result.select_dtypes(include=["object", "string"]).columns:
        result[col] = result[col].astype("string").str.strip()
        result[col] = result[col].replace("", pd.NA)

    for col in ["Transaction_Date", "Date"]:
        if col in result.columns:
            result[col] = pd.to_datetime(result[col], errors="coerce")

    numeric_cols = [
        "CustomerID", "Transaction_ID", "Tenure_Months", "Quantity",
        "Avg_Price", "Delivery_Charges", "GST", "Offline_Spend",
        "Online_Spend", "Month", "Discount_pct"
    ]

    for col in numeric_cols:
        if col in result.columns:
            result[col] = pd.to_numeric(result[col], errors="coerce")

    return result


# =============== Hàm số 5 ===============
def flag_iqr_outliers(df, columns):
    """Gắn cờ các giá trị ngoại lai theo phương pháp IQR.
    Hàm chỉ đánh dấu ngoại lai, không tự động xóa dòng dữ liệu.
    Người viết: Phan Bảo Châu

    Parameters
    ----------
    df : pandas.DataFrame
        Bảng dữ liệu đầu vào cần kiểm tra ngoại lai.
    columns : list
        Danh sách các cột số cần kiểm tra.

    Returns
    -------
    tuple
        Gồm hai đối tượng:
        - pandas.DataFrame: Bảng dữ liệu bổ sung các cột
          đánh dấu ngoại lai cho từng biến.
        - pandas.DataFrame: Bảng tổng hợp ngưỡng dưới,
          ngưỡng trên và số lượng giá trị ngoại lai.
    """
    result = df.copy()
    summary = []

    for col in columns:
        q1 = result[col].quantile(0.25)
        q3 = result[col].quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        flag = (result[col] < lower) | (result[col] > upper)
        result[f"{col}_outlier"] = flag.fillna(False)

        summary.append({
            "variable": col,
            "lower_bound": lower,
            "upper_bound": upper,
            "outlier_count": int(result[f"{col}_outlier"].sum())
        })

    return result, pd.DataFrame(summary)


# =============== Hàm số 6 ===============
def add_log_row(log_rows, step, action, reason, df_before, df_after):
    """Thêm một dòng thông tin vào nhật ký làm sạch dữ liệu.
    Người viết: Nguyễn Hoàng Gia Huy

    Parameters
    ----------
    log_rows : list
        Danh sách lưu các bản ghi nhật ký làm sạch.
    step : str
        Tên hoặc số thứ tự của bước xử lý.
    action : str
        Hành động được thực hiện trong bước xử lý.
    reason : str
        Lý do thực hiện hành động.
    df_before : pandas.DataFrame
        Bảng dữ liệu trước khi thực hiện xử lý.
    df_after : pandas.DataFrame
        Bảng dữ liệu sau khi thực hiện xử lý.

    Returns
    -------
    None
        Bổ sung một bản ghi vào log_rows và in thông tin
        về số lượng dòng dữ liệu trước và sau xử lý.
    """
    rows_before = len(df_before)
    rows_after = len(df_after)

    row = {
        "step": step,
        "rows_before": rows_before,
        "rows_after": rows_after,
        "rows_removed": rows_before - rows_after,
        "action": action,
        "reason": reason,
    }

    log_rows.append(row)
    print("Đã ghi nhật ký:", step, ":", rows_before, "->", rows_after, "dòng")


# =============== Hàm số 7 ===============
def check_table_size(df, min_rows=1000, min_cols=8):
    """Kiểm tra quy mô bảng dữ liệu theo yêu cầu của đề tài.
    Người viết: Nguyễn Hoàng Gia Huy

    Parameters
    ----------
    df : pandas.DataFrame
        Bảng dữ liệu cần kiểm tra.
    min_rows : int, default=1000
        Số dòng tối thiểu được yêu cầu.
    min_cols : int, default=8
        Số cột tối thiểu được yêu cầu.

    Returns
    -------
    bool
        True nếu bảng đạt cả hai điều kiện về số dòng
        và số cột; ngược lại trả về False.
    """
    row_count = df.shape[0]
    col_count = df.shape[1]

    print("Số dòng:", row_count, "| Số cột:", col_count)

    if row_count >= min_rows and col_count >= min_cols:
        print("Đạt yêu cầu quy mô của đề.")
        return True

    print("CHƯA đạt yêu cầu quy mô của đề.")
    return False

# =============== Hàm số 8 ===============
def label_day_type(df):
    """Gắn nhãn loại ngày cho từng dòng: Ngày thường, Ngày nghỉ lễ
    hoặc Black Friday week (Black Friday week được ưu tiên nếu trùng ngày lễ).
    Người viết: Phan Bảo Châu

    Parameters
    ----------
    df : pandas.DataFrame
        Bảng có hai cột cờ is_holiday và is_black_friday_week (0/1).

    Returns
    -------
    pandas.Series
        Nhãn loại ngày, cùng index với df.
    """
    labels = pd.Series("Ngày thường", index=df.index)
    labels[df["is_holiday"].eq(1)] = "Ngày nghỉ lễ"
    labels[df["is_black_friday_week"].eq(1)] = "Black Friday week"
    return labels
