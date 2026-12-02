"""从已完成的教学任务导出生成只读证据归档；归档不用于恢复任务或判定授权。"""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="页面下载的轨迹 JSON，或任务导出接口保存的完整响应")
    parser.add_argument("output", type=Path, help="新的派生 JSON 路径；不覆盖已有文件")
    args = parser.parse_args()
    original = args.source.read_bytes()
    document = json.loads(original)
    export = document.get("json", document) if isinstance(document, dict) else None
    if not isinstance(export, dict) or export.get("schema_version") != 1 or not isinstance(export.get("trajectory"), list):
        parser.error("需要教学任务的轨迹导出，不接受检查点或派生归档")
    task = export.get("task")
    if not isinstance(task, dict) or task.get("status") != "completed" or task.get("mode") not in ("demo", "guided", "challenge"):
        parser.error("只归档已完成的教学任务")
    proofs = task.get("evidence")
    if not isinstance(proofs, list):
        parser.error("任务导出缺少证据列表")

    groups = defaultdict(list)
    keep = set()
    for i, proof in enumerate(proofs):
        if not isinstance(proof, dict) or type(proof.get("supports")) is not bool:
            parser.error("证据缺少明确的支持或反证标记")
        if proof["supports"]:
            key = canonical([proof["criterion"], proof["task_id"], proof["task_version"], proof["batch_id"]])
            groups[key].append(i)
        else:
            keep.add(i)
    for indices in groups.values():
        keep.update((indices[0], indices[-1]))
    archive = canonical([proofs[i] for i in sorted(keep)])
    try:
        with open(args.output, "xb", opener=lambda path, flags: os.open(path, flags, 0o400)) as stream:
            stream.write(archive)
    except FileExistsError:
        parser.error("输出已存在；请指定新文件，原件和已有归档不会被覆盖")
    print(json.dumps({"source": str(args.source), "archive": str(args.output),
                      "source_sha256": hashlib.sha256(original).hexdigest(), "archive_sha256": hashlib.sha256(archive).hexdigest(),
                      "before": len(proofs), "after": len(keep), "canonical_bytes_before": len(canonical(proofs)),
                      "canonical_bytes_after": len(archive)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
