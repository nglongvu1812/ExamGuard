"""Made-up exam wording. Nothing here comes from a real exam or a real student."""

from __future__ import annotations

import random

SUBJECTS = {
    "toan": "TOÁN", "ly": "VẬT LÍ", "hoa": "HÓA HỌC", "sinh": "SINH HỌC", "su": "LỊCH SỬ", "dia": "ĐỊA LÍ",
    "gdcd": "GIÁO DỤC CÔNG DÂN", "tin": "TIN HỌC", "van": "NGỮ VĂN", "anh": "TIẾNG ANH",
}  # fmt: skip

NOUNS = [
    "hàm số", "đồ thị", "phương trình", "vật nặng", "con lắc đơn", "dòng điện", "dung dịch muối", "kim loại", "tế bào",
    "nhiễm sắc thể", "quần thể", "phong trào yêu nước", "chính sách kinh tế", "vùng đồng bằng", "khí hậu", "mạng máy tính",
    "thuật toán", "pháp luật", "công dân", "tác phẩm", "nhân vật", "bài thơ", "sóng cơ", "ánh sáng", "nguyên tử",
    "phản ứng hóa học", "hệ sinh thái", "cây trồng", "dân cư", "công nghiệp", "biển đảo", "hội nghị", "hiệp định",
    "khối chóp", "tam giác vuông", "mặt phẳng", "tập nghiệm", "cơ sở dữ liệu", "chương trình con", "ngân sách nhà nước",
    "quyền bình đẳng", "đột biến gen", "enzim", "este", "axit yếu", "từ trường", "điện trở", "thấu kính hội tụ",
]  # fmt: skip
ADJS = [
    "tăng dần", "giảm mạnh", "không đổi", "phát triển nhanh", "chậm lại", "đồng đều", "ổn định", "phức tạp", "đơn giản",
    "rất lớn", "rất nhỏ", "bền vững", "liên tục", "gián đoạn", "đồng biến", "nghịch biến", "có hại", "có lợi",
]  # fmt: skip
VERBS = [
    "quyết định", "làm thay đổi", "phụ thuộc vào", "tác động đến", "thúc đẩy", "hạn chế", "tạo điều kiện cho", "bảo vệ",
    "phản ánh", "quy định", "sinh ra", "chuyển hóa thành", "tỉ lệ thuận với", "cản trở", "mở đầu cho",
]  # fmt: skip
PLACES = ["Đồng bằng sông Hồng", "Tây Nguyên", "Đông Nam Bộ", "Bắc Trung Bộ", "miền Bắc", "miền Nam", "Đông Nam Á"]
ASKS = [
    "Phát biểu nào sau đây đúng?", "Phát biểu nào sau đây sai?", "Khẳng định nào sau đây là đúng?",
    "Nhận định nào sau đây không đúng?", "Giá trị của {n} bằng", "Đại lượng nào sau đây đặc trưng cho {n}?",
    "Kết luận nào dưới đây về {n} là chính xác nhất?", "Nguyên nhân chủ yếu làm cho {n} {a} là",
    "Yếu tố nào {v} {n}?", "Chọn đáp án đúng nhất.", "Số phát biểu đúng là", "Ý nghĩa của {n} là gì?",
    "Hãy cho biết {n} thuộc loại nào", "{n} có đặc điểm nào sau đây?",
]  # fmt: skip
LEADS = [
    "Cho {n} {a} trong điều kiện {x}.", "Một {n} có giá trị ban đầu {x} và {a}.", "Xét {n} trong khoảng thời gian {x} giây.",
    "Trong năm {y}, {n} ở {p} {a}.", "Ở {p}, {n} {v} {m}.", "Biết rằng {n} {v} {m}.", "Theo bài học, {n} {v} {m}.",
    "Cho hai điểm A({x}; {x2}) và B({x2}; {x}).", "Đặt vào hai đầu mạch điện áp {x} V.", "Hòa tan {x} gam {n} vào {x2} ml nước.",
    "Từ điểm A. kẻ đường thẳng vuông góc với mặt phẳng.", "Thực phẩm giàu vitamin C. có tác dụng tốt với {n}.",
    "Theo Điều {i}. Luật giáo dục, {n} {v} {m}.", "Gọi M là trung điểm của đoạn thẳng AB.",
]  # fmt: skip
EN_WORDS = [
    "student", "teacher", "village", "environment", "festival", "technology", "pollution", "volunteer", "journey",
    "culture", "decision", "weather", "library", "machine", "healthy", "expensive", "carefully", "quickly", "improve",
    "protect", "discover", "celebrate", "reduce", "energy", "forest", "language", "future", "career", "interview",
]  # fmt: skip
EN_STEMS = [
    "She ______ to the {w} every morning since {y}.", "If it rains, we ______ the {w}.", "The {w} was built ______ {y}.",
    "He asked me where the {w} ______.", "The more {w} we have, the ______ the {w2} is.",
    "Which of the following is NOT mentioned in the passage?", "The word \"it\" in paragraph {i} refers to ______.",
    "What is the main idea of the passage?", "The {w} which ______ last week is very {w2}.",
    "Tom: \"Would you like to join our {w}?\" - Mary: \"______\"",
]  # fmt: skip
EN_INSTRUCTIONS = [
    "Mark the letter A, B, C, or D on your answer sheet to indicate the word whose underlined part differs from the other three",
    "Mark the letter A, B, C or D to indicate the correct answer to each of the following questions",
    "Choose the word or phrase that best completes each sentence",
    "Read the following passage and mark the letter A, B, C, or D to indicate the correct answer to each of the questions",
    "Mark the letter A, B, C, or D to indicate the word CLOSEST in meaning to the underlined word",
]
SOLUTION_STEPS = [
    "Ta có {n} {v} {m} nên giá trị cần tìm là {x}.", "Áp dụng công thức ta được kết quả {x}.",
    "Vì {n} {a} nên các phương án còn lại sai.", "Thay số: {x} + {x2} = {s}.", "Suy ra {n} {a}.",
    "Phương án A sai vì {n} không {v} {m}.", "Dựa vào sách giáo khoa trang {i}, {n} {a}.",
]  # fmt: skip


class Writer:
    def __init__(self, rng: random.Random, subject: str) -> None:
        self.rng = rng
        self.subject = subject

    def number(self) -> str:
        r = self.rng
        return r.choice([str(r.randint(1, 99)), str(r.randint(100, 2000)), f"{r.randint(0, 20)},{r.randint(1, 99)}",
                         f"{r.randint(0, 9)}.{r.randint(1, 9)}", f"-{r.randint(1, 30)}"])  # fmt: skip

    def fill(self, text: str) -> str:
        r = self.rng
        x, x2 = r.randint(1, 60), r.randint(1, 60)
        out = text.format(
            n=r.choice(NOUNS), m=r.choice(NOUNS), a=r.choice(ADJS), v=r.choice(VERBS), p=r.choice(PLACES), x=x, x2=x2,
            s=x + x2, y=r.randint(1900, 2025), i=r.randint(1, 40), w=r.choice(EN_WORDS), w2=r.choice(EN_WORDS),
        )  # fmt: skip
        return out[0].upper() + out[1:]

    def stem(self) -> str:
        r = self.rng
        if self.subject == "anh":
            return self.fill(r.choice(EN_STEMS))
        parts = [self.fill(r.choice(LEADS)) for _ in range(r.choice([0, 0, 0, 1, 1, 2, 3]))]
        return " ".join([*parts, self.fill(r.choice(ASKS))])

    def statements(self) -> list[str]:
        return [self.fill("{n} {v} {m}.") for _ in range(self.rng.randint(3, 5))]

    def option(self, size: str) -> str:
        r = self.rng
        if size == "tiny":
            if self.subject in {"toan", "ly", "hoa", "tin"}:
                unit = r.choice(["", "", "", " cm", " m/s", " gam", " V", "%"])
                return r.choice([self.number() + unit, r.choice("xyzmabk") + " = " + self.number(), f"({r.randint(-9, 9)}; {r.randint(-9, 9)})",
                                 r.choice(["NaOH", "HCl", "Fe", "CuO", "I và II", "R", "AB", "1", "2", "3", "4"])])  # fmt: skip
            return r.choice(EN_WORDS) if self.subject == "anh" else r.choice([*NOUNS, *PLACES, str(r.randint(1858, 2020))])
        if self.subject == "anh":
            words = [r.choice(EN_WORDS) for _ in range(r.randint(2, 5 if size == "short" else 14))]
            return " ".join(words)
        if size == "short":
            return r.choice([self.fill("{n} {a}"), r.choice(NOUNS) + " và " + r.choice(NOUNS), self.fill("{v} {n}").lower()]) + r.choice(["", "."])
        text = self.fill("{n} {v} {m}")
        if size == "long":
            text += self.fill(", {n} {v} {m} và làm cho {m} ")[0:].lower() + r.choice(ADJS)
        return text + r.choice(["", "."])

    def passage(self) -> list[str]:
        r = self.rng
        out = []
        for _ in range(r.randint(1, 3)):
            if self.subject == "anh":
                sentences = [self.fill("The {w} and the {w2} help people {w} more {w2} in {y}.") for _ in range(r.randint(2, 6))]
            else:
                sentences = [self.fill(r.choice(["{n} {v} {m}.", "Năm {y}, {n} {a} ở {p}."])) for _ in range(r.randint(2, 6))]
            out.append(" ".join(sentences))
        return out

    def solution(self) -> list[str]:
        return [self.fill(self.rng.choice(SOLUTION_STEPS)) for _ in range(self.rng.randint(1, 4))]
