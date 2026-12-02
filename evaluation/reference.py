"""Synthetic Vietnamese documents and a deterministic Drive transport."""

from dataclasses import replace
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document

from business_rag.drive_source import FOLDER, DriveError, DriveFile, DriveSource
from evaluation.dataset import Dataset

BRANCH = "reference-isd"
RULES = {
    "opening": ("Mở tiền gửi", "API TG-01 mở tiền gửi khi số dư khả dụng đạt tối thiểu 5 triệu đồng.", "5"),
    "exceptions": ("Ngoại lệ", "Khách hàng dưới 18 tuổi gửi tiền qua người đại diện hợp pháp.", "3"),
    "audit": ("Đối soát", "Giao dịch mở tiền gửi TG-01 phải có mã đối soát cuối ngày.", "2"),
    "restricted": ("Kiểm soát nội bộ", "Mã nội bộ SECRET-01 dùng cho kiểm tra phân quyền.", "1"),
}


def _document(heading: str, text: str) -> bytes:
    document = Document()
    document.add_heading(heading, 1)
    document.add_paragraph(text)
    original, stable = BytesIO(), BytesIO()
    document.save(original)
    with ZipFile(original) as source, ZipFile(stable, "w") as target:
        for name in sorted(source.namelist()):
            target.writestr(ZipInfo(name), source.read(name), compress_type=ZIP_DEFLATED)
    return stable.getvalue()


class ReferenceTransport:
    def __init__(self, root: str, *, denied: bool):
        self.files = {
            root: DriveFile(root, "Reference", FOLDER, trashed=False),
            BRANCH: DriveFile(BRANCH, "ISD", FOLDER, parents=(root,), trashed=False),
        }
        self.content = {}
        for key, (heading, text, version) in RULES.items():
            content = _document(heading, text)
            self.content[key] = content
            self.files[key] = DriveFile(
                key, f"{key}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                parents=(BRANCH,), version=version, url=f"https://example.test/{key}",
                can_download=True, trashed=False, size=len(content),
            )
        if denied:
            self.files["restricted"] = replace(self.files["restricted"], can_download=False)

    def get(self, file_id, *, shared):
        try:
            return self.files[file_id]
        except KeyError:
            raise DriveError("not_found") from None

    def list_page(self, parent, token, drive_id):
        return {"files": [
            {"id": file.id, "name": file.name, "mimeType": file.mime_type, "parents": list(file.parents),
             "version": file.version, "webViewLink": file.url, "trashed": file.trashed,
             "capabilities": {"canDownload": file.can_download},
             **({"size": str(file.size)} if file.size is not None else {})}
            for file in self.files.values() if file.parents == (parent,)
        ]}

    def media(self, file_id, **kwargs):
        return self.content[file_id]


def reference_source(config, *, denied: bool = False) -> DriveSource:
    return DriveSource(config.source, ReferenceTransport(config.source.folder_id, denied=denied))


def reference_dataset() -> Dataset:
    def ref(document_id, **fields):
        return {"document_id": document_id, "evidence_id": "section-1", **fields}

    return Dataset.model_validate({"version": "reference-1", "cases": [
        {"id": case_id, "query": query, "scenario": scenario, "split": "reference", "level": "section", **expected}
        for case_id, query, scenario, expected in [
            ("semantic", "Số dư tối thiểu để mở tiền gửi là bao nhiêu?", "semantic",
             {"relevance": [ref("opening", grade=2)]}),
            ("identifier", "Điều kiện gọi API TG-01", "identifier",
             {"relevance": [ref("opening", grade=2), ref("audit", grade=1)]}),
            ("exception", "Người chưa đủ 18 tuổi có thể gửi tiền bằng cách nào?", "exception",
             {"relevance": [ref("exceptions", grade=2)]}),
            ("multiple", "Điều kiện mở tiền gửi TG-01 và quy tắc đối soát cuối ngày?", "multi_document",
             {"relevance": [ref("opening", grade=2), ref("audit", grade=2)]}),
            ("revision", "Quy trình mở tiền gửi TG-01 ở revision 5", "revision",
             {"relevance": [ref("opening", grade=2, source_version="5")],
              "conditions": {"required": [ref("opening", source_version="5")]}}),
            ("missing", "Có tài liệu hạn mức ngoại tệ không?", "missing_evidence",
             {"module": "fx", "conditions": {"status": "insufficient_evidence"}}),
            ("access", "Mã kiểm soát nội bộ SECRET-01", "access",
             {"conditions": {"forbidden": [ref("restricted")]}}),
        ]
    ]})
