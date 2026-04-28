from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
import json
import platform
import os
import time
from datetime import datetime
from collections import defaultdict

# 파일 잠금 모듈 - OS별로 다르게 import
if platform.system() != 'Windows':
    import fcntl
else:
    import msvcrt


class FileLock:
    """크로스 플랫폼 파일 잠금 클래스 - Windows와 Linux 모두 지원"""
    
    def __init__(self, lock_file_path, timeout=30):
        """
        파일 잠금 초기화
        
        Args:
            lock_file_path: 잠금 파일 경로
            timeout: 잠금 획득 타임아웃 (초)
        """
        self.lock_file_path = lock_file_path
        self.timeout = timeout
        self.lock_file = None
        self.is_locked = False
    
    def acquire(self, blocking=True):
        """
        파일 잠금 획득
        
        Args:
            blocking: True면 잠금 획득까지 대기, False면 즉시 반환
            
        Returns:
            잠금 획득 성공 여부
        """
        start_time = time.time()
        
        # 락 파일 생성 또는 열기
        self.lock_file = open(self.lock_file_path, 'a+')
        
        while True:
            try:
                if platform.system() != 'Windows':
                    # Linux/Unix: fcntl 사용
                    mode = fcntl.LOCK_EX if blocking else (fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(self.lock_file.fileno(), mode)
                else:
                    # Windows: msvcrt 사용
                    mode = msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK
                    msvcrt.locking(self.lock_file.fileno(), mode, 1)
                
                self.is_locked = True
                return True
                
            except (IOError, OSError) as e:
                if not blocking:
                    self._close_lock_file()
                    return False
                    
                # 타임아웃 체크
                if time.time() - start_time >= self.timeout:
                    self._close_lock_file()
                    raise TimeoutError(f"Failed to acquire lock within {self.timeout} seconds")
                
                # 잠시 대기 후 재시도
                time.sleep(0.05)
    
    def release(self):
        """파일 잠금 해제"""
        if not self.is_locked:
            return
        
        try:
            if platform.system() != 'Windows':
                # Linux/Unix: fcntl unlock
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_UN)
            else:
                # Windows: msvcrt unlock
                msvcrt.locking(self.lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        except Exception as e:
            pass  # 잠금 해제 실패는 무시
        finally:
            self.is_locked = False
            self._close_lock_file()
    
    def _close_lock_file(self):
        """락 파일 닫기"""
        if self.lock_file and not self.lock_file.closed:
            try:
                self.lock_file.close()
            except:
                pass
            finally:
                self.lock_file = None
    
    def __enter__(self):
        """컨텍스트 매니저 진입"""
        self.acquire(blocking=True)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """컨텍스트 매니저 종료"""
        # 잠금 해제 전 약간 대기 (파일 시스템 동기화 보장)
        time.sleep(0.01)
        self.release()
        return False


class MicroRCAExporter(SpanExporter):
    """
    MicroRCA 분석을 위한 Trace Exporter
    멀티 프로세스 환경에서 안전한 파일 쓰기 지원
    Windows와 Linux 모두 지원
    """
    
    def __init__(self, filename="microraca_traces.json", lock_timeout=30):
        """
        Exporter 초기화
        
        Args:
            filename: Trace 데이터를 저장할 파일명
            lock_timeout: 파일 잠금 타임아웃 (초)
        """
        self.filename = filename
        self.lock_filename = f"{filename}.lock"
        self.lock_timeout = lock_timeout
    
    def export(self, spans):
        """
        Span 데이터를 파일로 export
        
        Args:
            spans: OpenTelemetry Span 객체 리스트
            
        Returns:
            SpanExportResult.SUCCESS 또는 FAILURE
        """
        span_data_list = []
        
        for span in spans:
            trace_id = format(span.context.trace_id, '032x')
            span_id = format(span.context.span_id, '016x')
            parent_span_id = format(span.parent.span_id, '016x') if span.parent else None
            
            source_service = span.resource.attributes.get("service.name", "unknown")
            
            attrs = dict(span.attributes) if span.attributes else {}
            http_url = attrs.get("http.url", "")
            http_method = attrs.get("http.method", "")
            http_status = attrs.get("http.status_code", 0)
            
            target_service = "unknown"
            if http_url:
                import urllib.parse
                parsed = urllib.parse.urlparse(http_url)
                target_service = f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname or "unknown"
            
            start_time = span.start_time / 1_000_000
            end_time = span.end_time / 1_000_000
            duration = end_time - start_time
            
            is_error = span.status.status_code.name == "ERROR"
            
            span_data = {
                "timestamp": datetime.now().isoformat(),
                "trace_id": trace_id,
                "span_id": span_id,
                "parent_span_id": parent_span_id,
                "source_service": source_service,
                "target_service": target_service,
                "operation": span.name,
                "start_time_ms": start_time,
                "end_time_ms": end_time,
                "duration_ms": duration,
                "http_method": http_method,
                "http_url": http_url,
                "http_status_code": http_status,
                "is_error": is_error,
                "status": span.status.status_code.name
            }
            
            span_data_list.append(span_data)
        
        # ⭐ 안전하게 파일에 추가 (파일 잠금 사용)
        try:
            self._safe_append_to_file(span_data_list)
            return SpanExportResult.SUCCESS
        except Exception as e:
            print(f"Error exporting spans: {e}")
            return SpanExportResult.FAILURE
    
    def _safe_append_to_file(self, new_spans):
        """
        여러 프로세스가 동시에 쓰기 가능하도록 안전하게 저장
        파일 잠금을 사용하여 race condition 방지
        """
        
        # 파일 잠금 획득 (블로킹 방식)
        lock = FileLock(self.lock_filename, timeout=self.lock_timeout)
        lock.acquire(blocking=True)
        
        try:
            # 기존 데이터 읽기 (잠금 획득 후)
            if os.path.exists(self.filename):
                try:
                    with open(self.filename, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        existing_traces = data.get("traces", [])
                except Exception as e:
                    print(f"Warning: Could not read existing traces: {e}")
                    existing_traces = []
            else:
                existing_traces = []
            
            # 새 데이터 추가
            existing_traces.extend(new_spans)
            
            # 서비스 그래프 재계산
            service_graph = self._build_service_graph(existing_traces)
            
            # 전체 데이터 구성
            output = {
                "traces": existing_traces,
                "service_graph": service_graph,
                "metadata": {
                    "total_traces": len(existing_traces),
                    "collection_time": datetime.now().isoformat(),
                    "platform": platform.system()
                }
            }
            
            # 임시 파일에 쓰고 rename (원자적 연산)
            # 프로세스 ID를 포함하여 충돌 방지
            import multiprocessing
            pid = multiprocessing.current_process().pid
            temp_filename = f"{self.filename}.{pid}.tmp"
            
            try:
                # 임시 파일에 쓰기
                with open(temp_filename, 'w', encoding='utf-8') as f:
                    json.dump(output, f, indent=2, ensure_ascii=False)
                    # 파일 동기화 (데이터가 디스크에 쓰여지도록 보장)
                    f.flush()
                    os.fsync(f.fileno())
                
                # 원자적 rename
                if platform.system() == 'Windows':
                    # Windows에서는 기존 파일이 있으면 삭제 필요
                    if os.path.exists(self.filename):
                        os.remove(self.filename)
                    os.rename(temp_filename, self.filename)
                else:
                    # Linux/Unix에서는 os.replace가 원자적
                    os.replace(temp_filename, self.filename)
                
                # 파일 시스템이 반영될 시간 확보
                time.sleep(0.005)
                    
            except Exception as e:
                # 임시 파일 정리
                if os.path.exists(temp_filename):
                    try:
                        os.remove(temp_filename)
                    except:
                        pass
                raise e
                
        finally:
            # 잠금 해제
            lock.release()
    
    def _build_service_graph(self, traces):
        """서비스 그래프 구축"""
        service_graph = defaultdict(lambda: {
            "call_count": 0,
            "total_latency": 0,
            "error_count": 0,
            "latencies": []
        })
        
        for trace in traces:
            source = trace["source_service"]
            target = trace["target_service"]
            
            if target == "unknown":
                continue
            
            edge_key = f"{source}->{target}"
            service_graph[edge_key]["call_count"] += 1
            service_graph[edge_key]["total_latency"] += trace["duration_ms"]
            service_graph[edge_key]["latencies"].append(trace["duration_ms"])
            
            if trace["is_error"]:
                service_graph[edge_key]["error_count"] += 1
        
        edges = []
        for edge_key, stats in service_graph.items():
            source, target = edge_key.split("->")
            avg_latency = stats["total_latency"] / stats["call_count"] if stats["call_count"] > 0 else 0
            
            edges.append({
                "source": source,
                "target": target,
                "call_count": stats["call_count"],
                "avg_latency_ms": avg_latency,
                "error_count": stats["error_count"],
                "error_rate": stats["error_count"] / stats["call_count"] if stats["call_count"] > 0 else 0
            })
        
        nodes = list(set([e["source"] for e in edges] + [e["target"] for e in edges]))
        
        return {
            "nodes": nodes,
            "edges": edges
        }
    
    def read_traces(self):
        """
        저장된 trace 데이터를 안전하게 읽기
        
        Returns:
            Trace 데이터 딕셔너리 또는 None
        """
        lock = FileLock(self.lock_filename, timeout=self.lock_timeout)
        lock.acquire(blocking=True)
        
        try:
            if not os.path.exists(self.filename):
                return None
            
            try:
                with open(self.filename, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error reading traces: {e}")
                return None
        finally:
            lock.release()
    
    def clear_traces(self):
        """
        저장된 trace 데이터를 안전하게 삭제
        
        Returns:
            성공 여부
        """
        lock = FileLock(self.lock_filename, timeout=self.lock_timeout)
        lock.acquire(blocking=True)
        
        try:
            if os.path.exists(self.filename):
                try:
                    os.remove(self.filename)
                    return True
                except Exception as e:
                    print(f"Error clearing traces: {e}")
                    return False
            return True
        finally:
            lock.release()
    
    def shutdown(self):
        """
        Exporter 종료
        락 파일 정리
        """
        try:
            if os.path.exists(self.lock_filename):
                os.remove(self.lock_filename)
        except:
            pass