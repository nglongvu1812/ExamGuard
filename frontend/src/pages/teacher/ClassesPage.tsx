import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, FileUp, Plus, Search, Upload, UserPlus } from "lucide-react";
import {
  rosterApi,
  type ClassroomDTO,
  type ImportPreviewResponse,
  type StudentDTO,
} from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import { useConfirm } from "../../components/ConfirmDialog";

export function ClassesPage() {
  const askConfirm = useConfirm();
  const [classes, setClasses] = useState<ClassroomDTO[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<string>("");
  const [students, setStudents] = useState<StudentDTO[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create class
  const [addingClass, setAddingClass] = useState(false);
  const [newClassName, setNewClassName] = useState("");
  const [newYear, setNewYear] = useState("2026-2027");

  // Add student
  const [addingStudent, setAddingStudent] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");

  // Edit student
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");

  // Import CSV/XLSX dry-run
  const [previewData, setPreviewData] = useState<ImportPreviewResponse | null>(null);
  const [duplicatePolicy, setDuplicatePolicy] = useState<"skip" | "update_name">("skip");
  const [importing, setImporting] = useState(false);

  const loadClasses = useCallback(async () => {
    try {
      const list = await rosterApi.listClasses();
      setClasses(list);
      if (list.length === 0) setAddingClass(true);
      if (list.length > 0 && !selectedClassId) {
        setSelectedClassId(list[0]?.id ?? "");
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được danh sách lớp.");
    }
  }, [selectedClassId]);

  const loadStudents = useCallback(async (classId: string) => {
    if (!classId) {
      setStudents([]);
      return;
    }
    try {
      const rows = await rosterApi.listStudents(classId);
      setStudents(rows);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được danh sách học sinh.");
    }
  }, []);

  useEffect(() => {
    void loadClasses();
  }, [loadClasses]);

  useEffect(() => {
    void loadStudents(selectedClassId);
  }, [selectedClassId, loadStudents]);

  const handleCreateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newClassName.trim()) return;
    try {
      const created = await rosterApi.createClass(newClassName.trim(), newYear.trim());
      setNewClassName("");
      setAddingClass(false);
      setNotice(`Đã tạo lớp ${created.name}.`);
      await loadClasses();
      setSelectedClassId(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tạo được lớp.");
    }
  };

  const handleAddStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedClassId || !newCode.trim() || !newName.trim()) return;
    try {
      await rosterApi.createStudent(selectedClassId, newCode.trim(), newName.trim());
      setNewCode("");
      setNewName("");
      setNotice("Đã thêm học sinh.");
      await loadStudents(selectedClassId);
      await loadClasses();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thêm được học sinh.");
    }
  };

  const handleSaveEdit = async (studentId: string) => {
    if (!editingName.trim()) return;
    try {
      await rosterApi.updateStudent(studentId, editingName.trim());
      setEditingId(null);
      setNotice("Đã cập nhật họ tên (giữ nguyên mã và lịch sử điểm).");
      await loadStudents(selectedClassId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không cập nhật được họ tên.");
    }
  };

  const handleArchiveStudent = async (st: StudentDTO) => {
    if (!(await askConfirm({ title: "Lưu trữ học sinh", confirmLabel: "Lưu trữ", message: `Lưu trữ học sinh ${st.full_name} (${st.roster_code})? Lịch sử điểm cũ vẫn được giữ nguyên.` }))) {
      return;
    }
    try {
      await rosterApi.archiveStudent(st.id);
      setNotice(`Đã lưu trữ ${st.roster_code}.`);
      await loadStudents(selectedClassId);
      await loadClasses();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu trữ học sinh.");
    }
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedClassId) return;
    try {
      setImporting(true);
      const preview = await rosterApi.previewImport(selectedClassId, file);
      setPreviewData(preview);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không đọc được tệp danh sách.");
      setPreviewData(null);
    } finally {
      setImporting(false);
      e.target.value = "";
    }
  };

  const handleCommitImport = async () => {
    if (!previewData || !selectedClassId) return;
    try {
      setImporting(true);
      const summary = await rosterApi.commitImport(selectedClassId, previewData.rows, duplicatePolicy);
      setPreviewData(null);
      setNotice(
        `Đã nhập danh sách: Thêm mới ${summary.added}, Cập nhật tên ${summary.updated}, Bỏ qua ${summary.skipped}.`
      );
      await loadStudents(selectedClassId);
      await loadClasses();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi khi xác nhận nhập danh sách.");
    } finally {
      setImporting(false);
    }
  };

  const filteredStudents = students.filter(
    (s) =>
      s.roster_code.toLowerCase().includes(searchTerm.toLowerCase()) ||
      s.full_name.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Lớp học và danh sách học sinh</h1>
        <p className="mt-1 text-sm text-slate-600">
          Nhập một lần từ Excel hoặc CSV, dùng cho cả năm học. Mã học sinh không đổi được.
        </p>
      </div>

      {error ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-[250px_minmax(0,1fr)]">
        <section className="card p-4">
          <h2 className="font-semibold">Danh sách lớp</h2>
          <ul className="mt-3 space-y-1.5">
            {classes.map((cls) => (
              <li key={cls.id}>
                <button
                  type="button"
                  aria-pressed={selectedClassId === cls.id}
                  onClick={() => setSelectedClassId(cls.id)}
                  className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-left text-sm transition-colors ${
                    selectedClassId === cls.id ? "bg-navy font-semibold text-white" : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <span className="min-w-0 break-words">{cls.name}</span>
                  <span className="font-mono-data shrink-0 text-xs">{`${cls.student_count} em`}</span>
                </button>
              </li>
            ))}
            {classes.length === 0 ? <li className="text-sm text-slate-600">Chưa có lớp nào.</li> : null}
          </ul>
          {addingClass ? (
            <form
              aria-label="Thêm lớp"
              onSubmit={(e) => void handleCreateClass(e)}
              className="mt-3 space-y-3 border-t border-slate-200 pt-3 text-sm font-medium"
            >
              <label className="block">
                Tên lớp
                <input
                  type="text"
                  autoFocus
                  placeholder="Ví dụ: 12A1"
                  value={newClassName}
                  onChange={(e) => setNewClassName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
                />
              </label>
              <label className="block">
                Năm học
                <input
                  type="text"
                  value={newYear}
                  onChange={(e) => setNewYear(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
                />
              </label>
              <div className="flex gap-2">
                <button type="submit" className="btn btn-navy flex-1">
                  Tạo lớp
                </button>
                {classes.length > 0 ? (
                  <button type="button" onClick={() => setAddingClass(false)} className="btn btn-plain">
                    Thôi
                  </button>
                ) : null}
              </div>
            </form>
          ) : (
            <button type="button" onClick={() => setAddingClass(true)} className="btn btn-plain mt-3 w-full">
              <Plus aria-hidden="true" />
              Thêm lớp
            </button>
          )}
        </section>

        <section aria-label="Học sinh trong lớp" className="card overflow-hidden">
          {!selectedClassId ? (
            <p className="p-5 text-sm text-slate-600">Hãy tạo hoặc chọn một lớp ở cột bên trái.</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-3 p-5">
                <div className="relative min-w-52 flex-1">
                  <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-500" aria-hidden="true" />
                  <input
                    type="search"
                    aria-label="Tìm học sinh"
                    placeholder="Tìm theo mã học sinh hoặc họ tên"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 py-2 pr-3 pl-9 text-sm"
                  />
                </div>
                {addingStudent ? null : (
                  <button type="button" onClick={() => setAddingStudent(true)} className="btn btn-plain">
                    <UserPlus aria-hidden="true" />
                    Thêm học sinh
                  </button>
                )}
                <label className="btn btn-teal">
                  <FileUp aria-hidden="true" />
                  <span>{importing ? "Đang đọc tệp…" : "Nhập Excel, CSV"}</span>
                  <input type="file" accept=".csv,.xlsx" onChange={(e) => void handleFileSelect(e)} className="sr-only" />
                </label>
              </div>

              {/* What the file holds, before anything is written */}
              {previewData ? (
                <div className="mx-5 mb-5 space-y-3 rounded-lg border border-sky-200 bg-sky-50 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Xem trước danh sách trong tệp
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      <StatusBadge tone="success" label={`Mới: ${previewData.new_count}`} />
                      <StatusBadge tone="warning" label={`Trùng: ${previewData.conflict_count}`} />
                      <StatusBadge
                        tone="danger"
                        label={`Lỗi: ${previewData.invalid_count}`}
                        icon={<AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
                      />
                    </div>
                  </div>

                  {previewData.has_conflicts ? (
                    <div className="flex flex-wrap items-center gap-3 text-xs text-slate-800">
                      <span className="font-medium">Cách xử lý mã đã tồn tại:</span>
                      <label className="inline-flex items-center gap-1">
                        <input
                          type="radio"
                          checked={duplicatePolicy === "skip"}
                          onChange={() => setDuplicatePolicy("skip")}
                        />
                        Bỏ qua dòng trùng
                      </label>
                      <label className="inline-flex items-center gap-1">
                        <input
                          type="radio"
                          checked={duplicatePolicy === "update_name"}
                          onChange={() => setDuplicatePolicy("update_name")}
                        />
                        Cập nhật họ tên (giữ nguyên mã)
                      </label>
                    </div>
                  ) : null}

                  <div className="max-h-52 overflow-y-auto rounded border border-slate-200 bg-white">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
                        <tr>
                          <th className="p-2">Dòng</th>
                          <th className="p-2">Mã HS</th>
                          <th className="p-2">Họ tên</th>
                          <th className="p-2">Trạng thái</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {previewData.rows.map((r) => (
                          <tr key={`${r.row_number}-${r.roster_code}`}>
                            <td className="p-2 font-mono-data">{r.row_number}</td>
                            <td className="p-2 font-mono-data font-medium">{r.roster_code}</td>
                            <td className="p-2">{r.full_name}</td>
                            <td className="p-2 text-slate-600">{r.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setPreviewData(null)}
                      className="btn btn-plain btn-sm"
                    >
                      Hủy bỏ
                    </button>
                    <button
                      type="button"
                      onClick={handleCommitImport}
                      className="btn btn-navy btn-sm"
                    >
                      <Upload aria-hidden="true" />
                      Xác nhận nhập vào lớp
                    </button>
                  </div>
                </div>
              ) : null}

              {addingStudent ? (
                <form
                  aria-label="Thêm học sinh"
                  onSubmit={(e) => void handleAddStudent(e)}
                  className="mx-5 mb-5 flex flex-wrap items-end gap-3 rounded-lg bg-slate-50 p-4 text-sm font-medium ring-1 ring-slate-200"
                >
                  <label>
                    Mã học sinh
                    <input
                      type="text"
                      autoFocus
                      placeholder="Ví dụ: HS001"
                      value={newCode}
                      onChange={(e) => setNewCode(e.target.value)}
                      className="font-mono-data mt-1 block w-40 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
                    />
                  </label>
                  <label className="min-w-52 flex-1">
                    Họ và tên
                    <input
                      type="text"
                      value={newName}
                      onChange={(e) => setNewName(e.target.value)}
                      className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal"
                    />
                  </label>
                  <button type="submit" className="btn btn-navy">
                    Thêm vào lớp
                  </button>
                  <button type="button" onClick={() => setAddingStudent(false)} className="btn btn-plain">
                    Xong
                  </button>
                </form>
              ) : null}

              <div className="overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Mã HS</th>
                      <th>Họ tên</th>
                      <th>
                        <span className="sr-only">Thao tác</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredStudents.map((st) => (
                      <tr key={st.id}>
                        <td className="font-mono-data text-xs font-semibold whitespace-nowrap">{st.roster_code}</td>
                        <td>
                          {editingId === st.id ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <input
                                type="text"
                                aria-label={`Họ tên của ${st.roster_code}`}
                                autoFocus
                                value={editingName}
                                onChange={(e) => setEditingName(e.target.value)}
                                className="min-w-52 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                              />
                              <button type="button" onClick={() => void handleSaveEdit(st.id)} className="btn btn-navy btn-sm">
                                Lưu
                              </button>
                              <button type="button" onClick={() => setEditingId(null)} className="btn btn-plain btn-sm">
                                Hủy
                              </button>
                            </div>
                          ) : (
                            <span className="font-medium break-words">{st.full_name}</span>
                          )}
                        </td>
                        <td className="text-right whitespace-nowrap">
                          <button
                            type="button"
                            aria-label={`Sửa tên ${st.full_name}`}
                            onClick={() => {
                              setEditingId(st.id);
                              setEditingName(st.full_name);
                            }}
                            className="row-action"
                          >
                            Sửa tên
                          </button>
                          <button
                            type="button"
                            aria-label={`Lưu trữ ${st.full_name}`}
                            onClick={() => void handleArchiveStudent(st)}
                            className="ml-5 cursor-pointer font-semibold text-red-700 hover:underline"
                          >
                            Lưu trữ
                          </button>
                        </td>
                      </tr>
                    ))}
                    {filteredStudents.length === 0 ? (
                      <tr>
                        <td colSpan={3} className="py-6 text-center text-slate-600">
                          {students.length === 0 ? "Lớp này chưa có học sinh nào." : "Không có học sinh nào khớp."}
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
