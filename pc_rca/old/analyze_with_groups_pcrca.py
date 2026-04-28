"""
PC-RCA 기반 DB 서버 성능 이상 근본 원인 분석 + 그룹별 상세 분석
PC 알고리즘을 사용한 constraint-based causal discovery

Dependencies:
    pip install pandas numpy matplotlib seaborn causal-learn openpyxl
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Dict, Optional
import warnings
warnings.filterwarnings('ignore')

# 한글 폰트 설정 (Windows)
plt.rcParams['font.family'] = 'Malgun Gothic'
plt.rcParams['axes.unicode_minus'] = False

# causal-learn 라이브러리
try:
    from causallearn.search.ConstraintBased.PC import pc
    from causallearn.utils.cit import fisherz
    CAUSALLEARN_AVAILABLE = True
except ImportError:
    CAUSALLEARN_AVAILABLE = False
    print("⚠️ causal-learn이 설치되지 않았습니다.")
    print("   설치: pip install causal-learn")

# openpyxl 확인
try:
    import openpyxl
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False
    print("⚠️ openpyxl이 설치되지 않았습니다. Excel 파일은 생성되지 않습니다.")
    print("   설치: pip install openpyxl")


# =====================================================================
# 1. PC-RCA 클래스
# =====================================================================

class PC_RCA:
    """
    PC 알고리즘 기반 Root Cause Analysis
    
    PC 알고리즘은 조건부 독립성 테스트를 통해 인과 그래프를 학습합니다.
    """
    
    def __init__(self, alpha: float = 0.05, indep_test: str = 'fisherz'):
        """
        Parameters:
            alpha: 독립성 테스트의 유의수준 (default: 0.05)
            indep_test: 독립성 테스트 방법 ('fisherz', 'chisq', 'gsq')
        """
        self.alpha = alpha
        self.indep_test = indep_test
        self.graph = None  # PC 알고리즘으로 학습된 그래프
        self.var_names = None
        
    def fit(self, data: pd.DataFrame):
        """
        PC 알고리즘으로 인과 그래프 학습
        
        Parameters:
            data: 분석할 시계열 데이터 (shape: [n_samples, n_variables])
        """
        if not CAUSALLEARN_AVAILABLE:
            raise ImportError("causal-learn이 설치되지 않았습니다.")
        
        self.var_names = data.columns.tolist()
        data_array = data.values
        
        print(f"\n[PC 알고리즘 실행]")
        print(f"  변수 개수: {len(self.var_names)}")
        print(f"  샘플 개수: {len(data)}")
        print(f"  유의수준(alpha): {self.alpha}")
        
        # PC 알고리즘 실행
        cg = pc(
            data_array,
            alpha=self.alpha,
            indep_test=self.indep_test,
            show_progress=False
        )
        
        # GeneralGraph 객체에서 adjacency matrix 추출
        self.graph = cg.G.graph  # numpy array로 변환
        print(f"  ✓ 인과 그래프 학습 완료")
        
        return self
    
    def get_root_causes(self, target_var: str, top_k: int = 10) -> List[Tuple[str, float]]:
        """
        타겟 변수의 근본 원인 찾기
        
        PC 알고리즘으로 학습된 그래프에서 타겟 변수로 향하는
        엣지(인과 관계)를 가진 변수들을 근본 원인으로 식별
        
        Parameters:
            target_var: 분석 대상 변수 (anomaly가 발생한 메트릭)
            top_k: 반환할 최대 원인 개수
            
        Returns:
            List of (원인 변수명, 인과 강도 점수)
        """
        if self.graph is None:
            raise ValueError("먼저 fit() 메서드로 그래프를 학습하세요.")
        
        if target_var not in self.var_names:
            raise ValueError(f"변수 '{target_var}'가 데이터에 없습니다.")
        
        target_idx = self.var_names.index(target_var)
        causes = []
        
        # 그래프에서 타겟 변수로 향하는 엣지 찾기
        for i, var in enumerate(self.var_names):
            if i == target_idx:
                continue
            
            # graph[i, target_idx]: i -> target_idx 방향의 엣지
            # 1: 존재, -1: 반대 방향, 0: 없음
            edge_value = self.graph[i, target_idx]
            
            if edge_value == 1:  # i -> target 엣지가 있으면
                # 엣지 강도는 절대값으로 표현 (PC 알고리즘은 방향만 제공)
                strength = 1.0
                causes.append((var, strength))
            elif edge_value == -1:  # target -> i (역방향)
                # 이 경우 i는 원인이 아님
                pass
        
        # 변수명 알파벳 순으로 정렬 (PC는 강도를 제공하지 않으므로)
        causes.sort(key=lambda x: x[0])
        
        # Top K개만 반환
        return causes[:top_k]
    
    def get_causal_graph_matrix(self) -> pd.DataFrame:
        """
        인과 그래프를 DataFrame으로 반환
        
        Returns:
            DataFrame (shape: [n_vars, n_vars])
            값: 1 (i->j 엣지), -1 (j->i 엣지), 0 (엣지 없음)
        """
        if self.graph is None:
            raise ValueError("먼저 fit() 메서드로 그래프를 학습하세요.")
        
        return pd.DataFrame(
            self.graph,
            index=self.var_names,
            columns=self.var_names
        )


# =====================================================================
# 2. 데이터 로드 및 전처리
# =====================================================================

def load_and_prepare_data(csv_path: Path) -> Tuple[pd.DataFrame, np.ndarray, pd.Series]:
    """
    CSV 파일 로드 및 이상치 탐지
    
    Returns:
        data: 메트릭 데이터프레임
        anomaly_indices: 이상치 인덱스 배열
        datetime_series: 날짜/시간 시리즈
    """
    print("\n" + "="*70)
    print("1. 데이터 로드")
    print("="*70)
    
    df = pd.read_csv(csv_path)
    print(f"✓ CSV 로드: {csv_path.name}")
    print(f"  크기: {df.shape}")
    
    # datetime 컬럼 파싱
    datetime_col = df.columns[0]
    df[datetime_col] = pd.to_datetime(df[datetime_col])
    datetime_series = df[datetime_col].copy()
    
    # 메트릭 데이터만 추출 (datetime 제외)
    data = df.drop(columns=[datetime_col])
    
    # ⭐ 숫자 컬럼만 선택 (텍스트 컬럼 제외)
    numeric_cols = data.select_dtypes(include=[np.number]).columns
    if len(numeric_cols) < len(data.columns):
        excluded_cols = set(data.columns) - set(numeric_cols)
        print(f"  ⚠️  비숫자 컬럼 제외: {excluded_cols}")
    data = data[numeric_cols]
    
    print(f"  사용할 메트릭: {len(data.columns)}개")
    
    # 결측치 처리
    if data.isnull().any().any():
        print("  결측치 발견 → 선형 보간")
        data = data.interpolate(method='linear', limit_direction='both')
    
    # 이상치 탐지 (Z-score > 3)
    z_scores = np.abs((data - data.mean()) / data.std())
    anomaly_mask = (z_scores > 3).any(axis=1)
    anomaly_indices = np.where(anomaly_mask)[0]
    
    print(f"✓ 이상치 탐지 완료")
    print(f"  이상 시점: {len(anomaly_indices)}개 ({len(anomaly_indices)/len(data)*100:.1f}%)")
    
    return data, anomaly_indices, datetime_series


def select_important_metrics(data: pd.DataFrame, n_metrics: int = 15) -> Tuple[pd.DataFrame, List[str]]:
    """
    분산이 큰 상위 N개 메트릭 선택
    """
    print("\n" + "="*70)
    print("2. 중요 메트릭 선택")
    print("="*70)
    
    variances = data.var().sort_values(ascending=False)
    selected_cols = variances.head(n_metrics).index.tolist()
    selected_data = data[selected_cols].copy()
    
    print(f"✓ 상위 {n_metrics}개 메트릭 선택 (분산 기준)")
    for i, col in enumerate(selected_cols, 1):
        print(f"  {i:2d}. {col:30s} (분산: {variances[col]:.2e})")
    
    return selected_data, selected_cols


# =====================================================================
# 3. PC-RCA 실행
# =====================================================================

def run_pc_rca(data: pd.DataFrame, anomaly_indices: np.ndarray, 
               alpha: float = 0.05) -> PC_RCA:
    """
    PC 알고리즘으로 인과 그래프 학습
    
    Parameters:
        data: 메트릭 데이터
        anomaly_indices: 이상치 인덱스 (현재는 전체 데이터로 학습)
        alpha: PC 알고리즘의 유의수준
    
    Returns:
        PC_RCA 객체 (학습된 인과 그래프 포함)
    """
    print("\n" + "="*70)
    print("3. PC-RCA 인과 그래프 학습")
    print("="*70)
    
    if not CAUSALLEARN_AVAILABLE:
        raise ImportError("causal-learn이 설치되지 않았습니다.")
    
    # PC-RCA 객체 생성
    pcrca = PC_RCA(alpha=alpha, indep_test='fisherz')
    
    # 전체 데이터로 인과 그래프 학습
    # (이상 구간만 사용하면 샘플이 너무 적을 수 있음)
    pcrca.fit(data)
    
    print(f"✓ PC 알고리즘 완료")
    
    return pcrca


# =====================================================================
# 4. 이상 그룹 분석
# =====================================================================

def find_anomaly_groups(anomaly_indices: np.ndarray, max_gap: int = 3) -> List[List[int]]:
    """
    연속된 이상치를 그룹으로 묶기
    
    Parameters:
        anomaly_indices: 이상치 인덱스 배열
        max_gap: 그룹으로 간주할 최대 간격 (분)
    
    Returns:
        그룹 리스트 (각 그룹은 인덱스 리스트)
    """
    if len(anomaly_indices) == 0:
        return []
    
    groups = []
    current_group = [anomaly_indices[0]]
    
    for idx in anomaly_indices[1:]:
        if idx - current_group[-1] <= max_gap:
            current_group.append(idx)
        else:
            groups.append(current_group)
            current_group = [idx]
    
    groups.append(current_group)
    
    return groups


def analyze_single_anomaly_group(
    group_idx: int,
    group_indices: List[int],
    data: pd.DataFrame,
    datetime_series: pd.Series,
    pcrca: PC_RCA,
    output_dir: Path,
    context_window: int = 50,
    top_k: int = 5
) -> Optional[Dict]:
    """
    단일 이상 그룹 상세 분석
    
    Parameters:
        group_idx: 그룹 번호
        group_indices: 그룹에 속한 인덱스 리스트
        data: 전체 메트릭 데이터
        datetime_series: 날짜/시간 시리즈
        pcrca: 학습된 PC-RCA 객체
        output_dir: 출력 디렉토리
        context_window: 전후 맥락 윈도우 크기
        top_k: 표시할 최대 근본 원인 개수
    
    Returns:
        분석 결과 딕셔너리 (실패 시 None)
    """
    # 그룹 정보
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    duration = len(group_indices)
    
    start_time = datetime_series.iloc[start_idx]
    end_time = datetime_series.iloc[end_idx]
    
    # 가장 이상한 메트릭 찾기 (Z-score 최대)
    group_data = data.iloc[group_indices]
    z_scores = np.abs((group_data - data.mean()) / data.std())
    max_z_scores = z_scores.max(axis=0)
    target_var = max_z_scores.idxmax()
    target_z_score = max_z_scores.max()
    
    # PC-RCA로 근본 원인 찾기
    try:
        causes = pcrca.get_root_causes(target_var, top_k=top_k)
    except Exception as e:
        print(f"    ⚠️ RCA 실패: {e}")
        causes = []
    
    # 시각화
    output_file = output_dir / f"anomaly_group_{group_idx:03d}.png"
    
    # 전후 맥락 포함한 데이터 추출
    context_start = max(0, start_idx - context_window)
    context_end = min(len(data), end_idx + context_window + 1)
    
    context_data = data.iloc[context_start:context_end]
    context_datetime = datetime_series.iloc[context_start:context_end]
    
    # 그래프 그리기
    fig, axes = plt.subplots(2 + len(causes), 1, figsize=(14, 4 + 2*len(causes)))
    if not isinstance(axes, np.ndarray):
        axes = [axes]
    
    # 1. 타겟 변수
    ax = axes[0]
    ax.plot(context_datetime, context_data[target_var], label=target_var, linewidth=1.5)
    ax.axvspan(start_time, end_time, alpha=0.3, color='red', label='이상 구간')
    ax.set_ylabel(target_var, fontsize=10)
    ax.set_title(f"그룹 #{group_idx}: {start_time} ~ {end_time} ({duration}분)", fontsize=12, fontweight='bold')
    ax.legend(loc='upper right')
    ax.grid(True, alpha=0.3)
    
    # 2. 모든 메트릭 (정규화)
    ax = axes[1]
    normalized = (context_data - context_data.mean()) / context_data.std()
    for col in data.columns:
        ax.plot(context_datetime, normalized[col], alpha=0.5, linewidth=0.8)
    ax.axvspan(start_time, end_time, alpha=0.3, color='red')
    ax.set_ylabel('표준화된 값', fontsize=10)
    ax.set_title('모든 메트릭 (정규화)', fontsize=10)
    ax.grid(True, alpha=0.3)
    
    # 3. 근본 원인 메트릭들
    for i, (cause_var, strength) in enumerate(causes):
        ax = axes[2 + i]
        ax.plot(context_datetime, context_data[cause_var], 
                label=f"{cause_var}", color='orange', linewidth=1.5)
        ax.axvspan(start_time, end_time, alpha=0.3, color='red')
        ax.set_ylabel(cause_var, fontsize=9)
        ax.set_title(f"근본 원인 #{i+1}: {cause_var}", fontsize=10)
        ax.legend(loc='upper right')
        ax.grid(True, alpha=0.3)
    
    # X축 레이블은 마지막 subplot에만
    for ax in axes[:-1]:
        ax.set_xticklabels([])
    axes[-1].set_xlabel('시간', fontsize=10)
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=100, bbox_inches='tight')
    plt.close()
    
    print(f"  그룹 #{group_idx:3d}/{group_indices[0]:3d} 분석 중... ✓ {output_file.name}")
    
    # 결과 반환
    return {
        'group_idx': group_idx,
        'start_time': start_time,
        'end_time': end_time,
        'duration': duration,
        'target_var': target_var,
        'target_z_score': target_z_score,
        'causes': causes,  # List of (var_name, strength)
        'output_file': output_file.name
    }


def analyze_all_anomaly_groups(
    data: pd.DataFrame,
    anomaly_indices: np.ndarray,
    datetime_series: pd.Series,
    pcrca: PC_RCA,
    output_dir: Path,
    max_gap: int = 3,
    context_window: int = 50,
    top_k: int = 5
) -> Tuple[List[Dict], List[List[int]]]:
    """
    모든 이상 그룹 분석
    """
    print("\n" + "="*70)
    print("4. 이상 그룹별 상세 분석")
    print("="*70)
    
    # 출력 디렉토리 생성
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 이상 그룹 찾기
    groups = find_anomaly_groups(anomaly_indices, max_gap=max_gap)
    print(f"✓ 총 {len(groups)}개 이상 그룹 발견")
    
    # 첫 10개 그룹 미리보기
    print(f"\n[그룹 미리보기] (첫 10개)")
    for i, group in enumerate(groups[:10], 1):
        duration = len(group)
        start_time = datetime_series.iloc[group[0]]
        print(f"  그룹 #{i:3d}: {start_time} ({duration}분)")
    
    # 각 그룹 분석
    print(f"\n[상세 분석 시작...]")
    results = []
    
    for i, group in enumerate(groups, 1):
        try:
            result = analyze_single_anomaly_group(
                group_idx=i,
                group_indices=group,
                data=data,
                datetime_series=datetime_series,
                pcrca=pcrca,
                output_dir=output_dir,
                context_window=context_window,
                top_k=top_k
            )
            
            if result:
                results.append(result)
        
        except Exception as e:
            print(f"\n⚠️ 그룹 #{i} 분석 실패: {e}")
            continue
    
    print(f"\n{'='*70}")
    print(f"분석 완료: {len(results)}/{len(groups)}개 그룹")
    print(f"결과 저장: {output_dir.resolve()}/")
    print("="*70)
    
    return results, groups


# =====================================================================
# 5. 요약 리포트
# =====================================================================

def remove_timezone(dt):
    """
    Timestamp에서 timezone 제거 (Excel 호환)
    """
    if dt is None:
        return None
    
    if hasattr(dt, 'tz_localize'):
        if dt.tzinfo is not None:
            return dt.tz_localize(None)
        return dt
    
    if hasattr(dt, 'replace') and dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    
    return dt


def create_summary_report(results: List[Dict], groups: List[List[int]], 
                         datetime_series: pd.Series, output_dir: Path):
    """
    전체 요약 리포트 생성 (TXT + Excel)
    """
    print("\n[요약 리포트 생성 중...]")
    
    # TXT 리포트
    report_path = output_dir / 'anomaly_groups_summary.txt'
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("="*70 + "\n")
        f.write("PC-RCA 이상 그룹 분석 요약 리포트\n")
        f.write("="*70 + "\n\n")
        
        f.write(f"총 이상 그룹: {len(groups)}개\n")
        f.write(f"분석 성공: {len(results)}개\n\n")
        
        f.write("="*70 + "\n")
        f.write("그룹별 상세 정보\n")
        f.write("="*70 + "\n\n")
        
        for result in results:
            f.write(f"그룹 #{result['group_idx']}\n")
            f.write("-"*70 + "\n")
            f.write(f"  시작 시간: {result['start_time']}\n")
            f.write(f"  종료 시간: {result['end_time']}\n")
            f.write(f"  지속 시간: {result['duration']}분\n")
            f.write(f"  타겟 변수: {result['target_var']}\n")
            f.write(f"  Z-score: {result['target_z_score']:.2f}\n")
            f.write(f"  그래프: {result['output_file']}\n")
            
            f.write(f"\n  근본 원인 (Top {len(result['causes'])}):\n")
            if result['causes']:
                for i, (var, strength) in enumerate(result['causes'], 1):
                    f.write(f"    {i}. {var} (강도: {strength:.3f})\n")
            else:
                f.write("    (없음)\n")
            
            f.write("\n")
    
    print(f"✓ TXT 리포트: {report_path.name}")
    
    # Excel 리포트 (openpyxl 사용 가능한 경우)
    if EXCEL_AVAILABLE:
        excel_path = output_dir / 'anomaly_groups_summary.xlsx'
        
        rows = []
        for result in results:
            # Timezone 제거
            start_time_no_tz = remove_timezone(result['start_time'])
            end_time_no_tz = remove_timezone(result['end_time'])
            
            # 근본 원인을 문자열로 변환
            causes_str = ", ".join([f"{var}({strength:.3f})" 
                                   for var, strength in result['causes']]) if result['causes'] else "(없음)"
            
            rows.append({
                '그룹': result['group_idx'],
                '시작시간': start_time_no_tz,
                '종료시간': end_time_no_tz,
                '지속(분)': result['duration'],
                '타겟변수': result['target_var'],
                'Z-score': result['target_z_score'],
                '근본원인': causes_str,
                '그래프': result['output_file']
            })
        
        df_summary = pd.DataFrame(rows)
        df_summary.to_excel(excel_path, index=False, engine='openpyxl')
        
        print(f"✓ Excel 요약: {excel_path.name}")
    else:
        print("⚠️ openpyxl 미설치로 Excel 파일 생성 생략")


# =====================================================================
# 6. 메인 실행
# =====================================================================

def main():
    """
    메인 실행 함수
    """
    print("\n" + "="*70)
    print("PC-RCA 기반 DB 서버 RCA 분석 + 이상 그룹별 상세 분석")
    print("="*70)
    
    if not CAUSALLEARN_AVAILABLE:
        print("\n[ERROR] causal-learn이 설치되지 않았습니다.")
        print("설치: pip install causal-learn")
        return
    
    # 경로 설정
    project_root = Path(__file__).resolve().parent.parent
    csv_path = project_root / 'data' / 'db_linux_nonPeak_merged_2025-05-27_10-51-17-056518_0900.csv'
    output_dir = project_root / 'pc_rca' / 'outputs' / 'anomaly_groups_pcrca'
    
    
    if not csv_path.exists():
        print(f"\n[ERROR] CSV 파일을 찾을 수 없습니다: {csv_path}")
        return
    
    # 분석 실행
    data, anomaly_indices, datetime_series = load_and_prepare_data(csv_path)
    selected_data, selected_cols = select_important_metrics(data, n_metrics=15)
    pcrca = run_pc_rca(selected_data, anomaly_indices, alpha=0.05)
    
    # 이상 그룹별 상세 분석
    results, groups = analyze_all_anomaly_groups(
        data=selected_data,
        anomaly_indices=anomaly_indices,
        datetime_series=datetime_series,
        pcrca=pcrca,
        output_dir=output_dir,
        max_gap=3,
        context_window=50,
        top_k=5
    )
    
    # 요약 리포트
    create_summary_report(results, groups, datetime_series, output_dir)
    
    print("\n" + "="*70)
    print("모든 분석 완료!")
    print(f"결과 저장: {output_dir.resolve()}")
    print(f"  - 이상 그룹 그래프: anomaly_groups_pcrca/ 폴더")
    print(f"  - TXT 요약: anomaly_groups_summary.txt")
    if EXCEL_AVAILABLE:
        print(f"  - Excel 요약: anomaly_groups_summary.xlsx")
    print("="*70 + "\n")
    
    return selected_data, anomaly_indices, pcrca, results


if __name__ == "__main__":
    try:
        data, anomaly_indices, pcrca, results = main()
        print("\n✅ 실행 성공!")
    except Exception as e:
        print(f"\n[ERROR] 실행 중 오류:")
        print(f"  {e}")
        import traceback
        traceback.print_exc()
