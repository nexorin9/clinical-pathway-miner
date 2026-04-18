"""
api_server.py
=============
FastAPI 服务器模块 - 临床路径变体挖掘与遵从度量化系统 REST API

功能：
1. POST /analyze - 上传 XES + XML 文件，分析并返回报告
2. GET /report/{report_id} - 获取历史报告
3. GET /health - 健康检查

用法:
    uvicorn src.python.api_server:app --host 0.0.0.0 --port 8000
    python -m uvicorn src.python.api_server:app --host 0.0.0.0 --port 8000
"""

import os
import uuid
import json
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import logging

# Import the main pipeline
from .main import run_full_pipeline, validate_xes_input, validate_pathway_xml

# Setup logging
from .logging_config import setup_logging

# Global report storage (in-memory for simplicity; in production use Redis/DB)
REPORTS: Dict[str, Dict[str, Any]] = {}
REPORT_DIR = Path("data/api_reports")

# Ensure report directory exists
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Logger
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown events."""
    setup_logging()
    logger.info("API Server starting up...")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    yield
    logger.info("API Server shutting down...")


# Create FastAPI app
app = FastAPI(
    title="Clinical Pathway Miner API",
    description="临床路径变体挖掘与遵从度量化系统 REST API",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_report_path(report_id: str) -> Path:
    """Get the file path for a report."""
    return REPORT_DIR / f"{report_id}.json"


def save_report(report_id: str, data: Dict[str, Any]) -> Path:
    """Save report to disk."""
    path = get_report_path(report_id)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path


def load_report(report_id: str) -> Optional[Dict[str, Any]]:
    """Load report from disk."""
    path = get_report_path(report_id)
    if path.exists():
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None


async def run_analysis(
    report_id: str,
    xes_content: bytes,
    xml_content: bytes,
    department: Optional[str] = None,
    algorithm: str = 'inductive'
) -> Dict[str, Any]:
    """
    Run the analysis pipeline in a background task.

    Args:
        report_id: Unique report identifier
        xes_content: XES file content
        xml_content: XML pathway definition content
        department: Optional department filter
        algorithm: Process mining algorithm

    Returns:
        Analysis results dictionary
    """
    temp_dir = None
    try:
        # Create temp directory for files
        temp_dir = tempfile.mkdtemp()
        xes_path = os.path.join(temp_dir, "input.xes")
        xml_path = os.path.join(temp_dir, "pathway.xml")
        output_json = os.path.join(temp_dir, "result.json")

        # Write uploaded content to temp files
        with open(xes_path, 'wb') as f:
            f.write(xes_content)

        with open(xml_path, 'wb') as f:
            f.write(xml_content)

        # Run the pipeline
        results = run_full_pipeline(
            input_xes=xes_path,
            pathway_xml=xml_path,
            department=department,
            output_json=output_json,
            algorithm=algorithm,
            verbose=False
        )

        # Load the saved JSON report
        if os.path.exists(output_json):
            with open(output_json, 'r', encoding='utf-8') as f:
                report_data = json.load(f)
        else:
            # Build report from results if JSON wasn't saved properly
            report_data = {
                'metadata': results.get('metadata', {}),
                'status': results.get('status', 'unknown'),
                'pathway_name': results.get('pathway_name', ''),
                'compliance_rate': results.get('compliance_rate', 0),
                'conformance_summary': results.get('conformance_summary', {}),
                'department_summary': results.get('department_summary', {}),
                'deviation_report': results.get('deviation_report', {}),
                'petri_net_info': results.get('petri_net_info', {})
            }

        # Add report metadata
        report_data['report_id'] = report_id
        report_data['created_at'] = datetime.now().isoformat()

        # Save to persistent storage
        save_report(report_id, report_data)
        REPORTS[report_id] = report_data

        logger.info(f"Analysis completed: report_id={report_id}")
        return report_data

    except Exception as e:
        logger.error(f"Analysis failed: report_id={report_id}, error={str(e)}")
        error_report = {
            'report_id': report_id,
            'status': 'error',
            'error': str(e),
            'created_at': datetime.now().isoformat()
        }
        REPORTS[report_id] = error_report
        save_report(report_id, error_report)
        return error_report

    finally:
        # Cleanup temp directory
        if temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)


@app.get("/health")
async def health_check():
    """
    健康检查接口

    Returns:
        {'status': 'ok', 'timestamp': '...', 'version': '1.0.0'}
    """
    return {
        'status': 'ok',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0',
        'service': 'clinical-pathway-miner-api'
    }


@app.post("/analyze")
async def analyze(
    background_tasks: BackgroundTasks,
    xes_file: UploadFile = File(...),
    pathway_xml: UploadFile = File(...),
    department: Optional[str] = Form(None),
    algorithm: str = Form('inductive')
):
    """
    上传 XES + XML 文件，执行临床路径分析

    Args:
        xes_file: XES 格式事件日志
        pathway_xml: XML 临床路径定义
        department: 可选，限定分析的科室
        algorithm: 过程发现算法

    Returns:
        包含 report_id 的响应，用于查询结果
    """
    # Validate file types
    if not xes_file.filename.endswith(('.xes', '.xml')):
        raise HTTPException(
            status_code=400,
            detail="XES 文件必须是 .xes 或 .xml 扩展名"
        )

    if not pathway_xml.filename.endswith('.xml'):
        raise HTTPException(
            status_code=400,
            detail="路径定义文件必须是 .xml 扩展名"
        )

    # Generate report ID
    report_id = str(uuid.uuid4())[:8]

    # Read file contents
    xes_content = await xes_file.read()
    xml_content = await pathway_xml.read()

    # Quick validation of XES content
    try:
        # Write to temp file for validation
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.xes', delete=False) as tmp:
            tmp.write(xes_content)
            tmp_path = tmp.name

        is_valid, error_msg = validate_xes_input(tmp_path, strict=False)
        os.unlink(tmp_path)

        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail=f"XES 文件验证失败: {error_msg}"
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"XES 文件验证失败: {str(e)}"
        )

    # Quick validation of XML content
    try:
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.xml', delete=False) as tmp:
            tmp.write(xml_content)
            tmp_path = tmp.name

        is_valid, error_msg = validate_pathway_xml(tmp_path, strict=False)
        os.unlink(tmp_path)

        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail=f"XML 路径定义验证失败: {error_msg}"
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"XML 路径定义验证失败: {str(e)}"
        )

    # Run analysis synchronously for now (BackgroundTasks has module import issues in uvicorn)
    logger.info(f"Starting synchronous analysis: report_id={report_id}")

    try:
        result = await run_analysis(
            report_id,
            xes_content,
            xml_content,
            department,
            algorithm
        )

        if result['status'] == 'success':
            return result
        else:
            raise HTTPException(
                status_code=500,
                detail=f"分析失败: {result.get('error', '未知错误')}"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Analysis failed: report_id={report_id}, error={str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"分析执行异常: {str(e)}"
        )


@app.get("/report/{report_id}")
async def get_report(report_id: str):
    """
    获取分析报告

    Args:
        report_id: 分析报告ID

    Returns:
        完整的分析报告 JSON
    """
    # Check in-memory cache first
    if report_id in REPORTS:
        report = REPORTS[report_id]
    else:
        # Try loading from disk
        report = load_report(report_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail=f"报告不存在: {report_id}"
        )

    return report


@app.get("/reports")
async def list_reports(limit: int = 10, offset: int = 0):
    """
    列出最近的报告

    Args:
        limit: 返回数量限制
        offset: 偏移量

    Returns:
        报告列表
    """
    # Combine disk and memory reports
    all_reports = []

    # Load from disk
    if REPORT_DIR.exists():
        for f in REPORT_DIR.glob("*.json"):
            try:
                with open(f, 'r', encoding='utf-8') as fp:
                    data = json.load(fp)
                    all_reports.append({
                        'report_id': data.get('report_id', f.stem),
                        'status': data.get('status', 'unknown'),
                        'pathway_name': data.get('pathway_name', ''),
                        'compliance_rate': data.get('compliance_rate', 0),
                        'created_at': data.get('created_at', '')
                    })
            except Exception:
                continue

    # Add in-memory reports not yet saved to disk
    for rid, data in REPORTS.items():
        if not any(r['report_id'] == rid for r in all_reports):
            all_reports.append({
                'report_id': rid,
                'status': data.get('status', 'unknown'),
                'pathway_name': data.get('pathway_name', ''),
                'compliance_rate': data.get('compliance_rate', 0),
                'created_at': data.get('created_at', '')
            })

    # Sort by created_at descending
    all_reports.sort(key=lambda x: x.get('created_at', ''), reverse=True)

    # Apply pagination
    return {
        'total': len(all_reports),
        'limit': limit,
        'offset': offset,
        'reports': all_reports[offset:offset + limit]
    }


@app.delete("/report/{report_id}")
async def delete_report(report_id: str):
    """
    删除指定报告

    Args:
        report_id: 分析报告ID

    Returns:
        删除结果
    """
    # Remove from memory
    if report_id in REPORTS:
        del REPORTS[report_id]

    # Remove from disk
    path = get_report_path(report_id)
    if path.exists():
        path.unlink()
        return {'status': 'deleted', 'report_id': report_id}

    raise HTTPException(
        status_code=404,
        detail=f"报告不存在: {report_id}"
    )


@app.get("/")
async def root():
    """API 根路径信息"""
    return {
        'name': 'Clinical Pathway Miner API',
        'version': '1.0.0',
        'endpoints': {
            'health': 'GET /health',
            'analyze': 'POST /analyze',
            'report': 'GET /report/{report_id}',
            'reports': 'GET /reports',
            'docs': 'GET /docs'
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)