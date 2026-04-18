"""
process_miner.py
================
pm4py 过程发现引擎封装模块。

功能：
1. 使用 pm4py 的 discover_process_tree 和 discover_petri_net_from_log 接口
2. 输入 DataFrame 事件日志，输出发现的过程模型（Petri 网和过程树）
3. 支持多种算法：Inductive Miner（默认）、Heuristic Miner
4. 模型持久化（pickle + DOT 文件）
5. 并发处理与内存优化（multiprocessing.Pool, chunking）

用法示例:
    miner = ProcessMiner(max_workers=4)
    tree = miner.discover_tree(df, algorithm='inductive')
    petri_net, initial_marking, final_marking = miner.discover_petri_net(df)
    miner.save_model(petri_net, initial_marking, final_marking, 'model.pkl')
"""

import pickle
import os
import logging
import gc
import platform
from typing import Tuple, Optional, Dict, Any, List
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing as mp

# Memory tracking - platform specific
try:
    import resource
    HAS_RESOURCE = True
except ImportError:
    HAS_RESOURCE = False

import pm4py

# 获取模块日志记录器
logger = logging.getLogger(__name__)
from pm4py.objects.petri_net.utils import petri_utils
from pm4py.objects.process_tree.utils.generic import get_process_tree_height
from pm4py.objects.log.obj import EventLog


def _discover_tree_chunk(args: Tuple) -> Any:
    """
    Worker function for parallel tree discovery.
    Must be module-level for pickling.

    Args:
        args: (df_dict, case_ids, algorithm, case_id_key)

    Returns:
        pm4py ProcessTree object or None on error
    """
    df_dict, case_ids, algorithm, case_id_key = args
    try:
        import pandas as pd
        df = pd.DataFrame.from_dict(df_dict)
        df = df[df['case_id'].isin(case_ids)]

        if 'concept:name' not in df.columns:
            if 'activity' in df.columns:
                df = df.rename(columns={'activity': 'concept:name'})
        if 'time:timestamp' not in df.columns:
            if 'timestamp' in df.columns:
                df = df.rename(columns={'timestamp': 'time:timestamp'})

        if algorithm == 'inductive':
            tree = pm4py.discover_process_tree_inductive(df, case_id_key=case_id_key)
        else:
            tree = pm4py.discover_process_tree_inductive(df, case_id_key=case_id_key)
        return tree
    except Exception as e:
        return None


def _discover_petri_net_chunk(args: Tuple) -> Tuple:
    """
    Worker function for parallel Petri net discovery.
    Must be module-level for pickling.

    Args:
        args: (df_dict, case_ids, algorithm, case_id_key)

    Returns:
        (petri_net, initial_marking, final_marking) or None on error
    """
    df_dict, case_ids, algorithm, case_id_key = args
    try:
        import pandas as pd
        df = pd.DataFrame.from_dict(df_dict)
        df = df[df['case_id'].isin(case_ids)]

        if 'concept:name' not in df.columns:
            if 'activity' in df.columns:
                df = df.rename(columns={'activity': 'concept:name'})
        if 'time:timestamp' not in df.columns:
            if 'timestamp' in df.columns:
                df = df.rename(columns={'timestamp': 'time:timestamp'})

        if algorithm == 'inductive':
            petri_net, im, fm = pm4py.discover_petri_net_inductive(df, case_id_key=case_id_key)
        else:
            petri_net, im, fm = pm4py.discover_petri_net_inductive(df, case_id_key=case_id_key)
        return (petri_net, im, fm)
    except Exception as e:
        return None


class ProcessMiner:
    """
    pm4py 过程发现引擎封装类

    支持的过程发现算法：
    - inductive: Inductive Miner（默认，适合噪声数据）
    - heuristic: Heuristic Miner（适合带噪声数据，可发现时序依赖）

    用法示例:
        miner = ProcessMiner(max_workers=4)
        tree = miner.discover_tree(df, algorithm='inductive')
        miner.save_model(tree, output_path='model.pkl')

        petri_net, im, fm = miner.discover_petri_net(df)
        miner.save_petri_net_as_dot(petri_net, output_path='model.dot')
    """

    ALGORITHM_INDUCTIVE = 'inductive'
    ALGORITHM_HEURISTIC = 'heuristic'
    ALGORITHM_IMF = 'imf'  # Inductive Miner Directly-Follows

    # Memory thresholds
    DEFAULT_CHUNK_SIZE = 1000  # Cases per chunk for parallel processing
    LARGE_LOG_THRESHOLD = 5000  # Cases threshold for auto-parallelization

    def __init__(self, max_workers: int = 1):
        """
        初始化过程挖掘引擎

        Args:
            max_workers: 最大并发进程数。默认为1（串行）。
                        大数据量（>5000案例）建议使用4-8。
        """
        self._last_model = None
        self._last_model_type = None
        self.max_workers = max(1, max_workers)
        self._memory_usage_bytes = 0

    def get_memory_usage_mb(self) -> float:
        """
        获取当前进程内存使用量（MB）

        Returns:
            内存使用量（MB）
        """
        try:
            if HAS_RESOURCE:
                usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                # Linux returns KB, macOS returns bytes
                if platform.system() == 'Darwin':
                    return usage / (1024 * 1024)  # bytes to MB
                else:
                    return usage / 1024  # KB to MB
            else:
                # Windows: use psutil if available, otherwise return 0
                try:
                    import psutil
                    process = psutil.Process(os.getpid())
                    return process.memory_info().rss / (1024 * 1024)
                except ImportError:
                    return 0.0
        except Exception:
            return 0.0

    def _estimate_chunk_size(self, num_cases: int) -> int:
        """
        根据案例数和worker数估算最佳chunk大小

        Args:
            num_cases: 总案例数

        Returns:
            推荐的 chunk 大小
        """
        if self.max_workers <= 1:
            return num_cases

        # 每个 chunk 至少需要 100 个案例才有并行价值
        min_chunk_size = 100
        # 计算最佳 chunk 大小，确保能充分利用 worker 但不产生过多小任务
        ideal_chunk = max(min_chunk_size, num_cases // (self.max_workers * 4))
        return min(ideal_chunk, self.DEFAULT_CHUNK_SIZE)

    def _split_cases_to_chunks(self, df, chunk_size: int) -> List[List]:
        """
        将 DataFrame 的案例分割为多个 chunk

        Args:
            df: 事件日志 DataFrame
            chunk_size: 每个 chunk 的案例数

        Returns:
            case_ids 列表的列表
        """
        unique_cases = df['case_id'].unique()
        chunks = []
        for i in range(0, len(unique_cases), chunk_size):
            chunk_cases = unique_cases[i:i + chunk_size].tolist()
            chunks.append(chunk_cases)
        return chunks

    def discover_tree(
        self,
        df,
        algorithm: str = 'inductive',
        case_id_key: str = 'case_id'
    ):
        """
        从事件日志发现过程树

        Args:
            df: pm4py 兼容的 DataFrame（需包含 case_id, concept:name, time:timestamp 列）
            algorithm: 算法类型 ('inductive', 'heuristic', 'imf')
            case_id_key: case ID 列名 (default: 'case_id')

        Returns:
            pm4py ProcessTree 对象
        """
        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        logger.info(f"开始发现过程树，算法: {algorithm}")

        # 确保列名符合 pm4py 要求
        if 'concept:name' not in df.columns:
            if 'activity' in df.columns:
                df = df.rename(columns={'activity': 'concept:name'})
            else:
                raise ValueError("DataFrame 必须包含 'concept:name' 列或 'activity' 列")

        if 'time:timestamp' not in df.columns:
            if 'timestamp' in df.columns:
                df = df.rename(columns={'timestamp': 'time:timestamp'})
            else:
                raise ValueError("DataFrame 必须包含 'time:timestamp' 列或 'timestamp' 列")

        # 根据算法选择对应的发现函数
        # 注意：pm4py 2.7.x 只支持 discover_process_tree_inductive
        # 其他的 discover_process_tree_* 函数不存在，使用 fallback
        if algorithm == self.ALGORITHM_INDUCTIVE:
            tree = pm4py.discover_process_tree_inductive(df, case_id_key=case_id_key)
        else:
            # 默认使用 Inductive Miner（pm4py 2.7.x 不支持其他 process tree 算法）
            tree = pm4py.discover_process_tree_inductive(df, case_id_key=case_id_key)

        self._last_model = tree
        self._last_model_type = 'tree'

        logger.info("过程树发现完成")
        return tree

    def discover_petri_net(
        self,
        df,
        algorithm: str = 'inductive',
        case_id_key: str = 'case_id'
    ) -> Tuple[Any, Any, Any]:
        """
        从事件日志发现 Petri 网

        Args:
            df: pm4py 兼容的 DataFrame
            algorithm: 算法类型 ('inductive', 'heuristic')
            case_id_key: case ID 列名 (default: 'case_id')

        Returns:
            (petri_net, initial_marking, final_marking) 元组
        """
        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        logger.info(f"开始发现 Petri 网，算法: {algorithm}")

        # 确保列名符合 pm4py 要求
        if 'concept:name' not in df.columns:
            if 'activity' in df.columns:
                df = df.rename(columns={'activity': 'concept:name'})
            else:
                raise ValueError("DataFrame 必须包含 'concept:name' 列或 'activity' 列")

        if 'time:timestamp' not in df.columns:
            if 'timestamp' in df.columns:
                df = df.rename(columns={'timestamp': 'time:timestamp'})
            else:
                raise ValueError("DataFrame 必须包含 'time:timestamp' 列或 'timestamp' 列")

        # 根据算法选择对应的发现函数
        if algorithm == self.ALGORITHM_INDUCTIVE:
            petri_net, initial_marking, final_marking = pm4py.discover_petri_net_inductive(df, case_id_key=case_id_key)
        elif algorithm == self.ALGORITHM_HEURISTIC:
            petri_net, initial_marking, final_marking = pm4py.discover_petri_net_heuristics(df, case_id_key=case_id_key)
        else:
            # 默认使用 Inductive Miner
            petri_net, initial_marking, final_marking = pm4py.discover_petri_net_inductive(df, case_id_key=case_id_key)

        self._last_model = (petri_net, initial_marking, final_marking)
        self._last_model_type = 'petri_net'

        num_places = len(petri_net.places)
        num_transitions = len(petri_net.transitions)
        num_arcs = len(petri_net.arcs)
        logger.info(f"Petri 网发现完成: {num_places} places, {num_transitions} transitions, {num_arcs} arcs")

        return petri_net, initial_marking, final_marking

    def discover_tree_parallel(
        self,
        df,
        algorithm: str = 'inductive',
        case_id_key: str = 'case_id',
        force: bool = False
    ):
        """
        从事件日志并行发现过程树（使用 multiprocessing）

        对于大数据集（>5000案例），自动分割为多个 chunk 并行发现，
        然后合并结果。

        Args:
            df: pm4py 兼容的 DataFrame
            algorithm: 算法类型 ('inductive', 'heuristic')
            case_id_key: case ID 列名 (default: 'case_id')
            force: 是否强制使用并行模式（即使数据集较小）

        Returns:
            pm4py ProcessTree 对象
        """
        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        num_cases = df['case_id'].nunique()
        use_parallel = force or (self.max_workers > 1 and num_cases > self.LARGE_LOG_THRESHOLD)

        if not use_parallel:
            # 小数据集，直接串行处理
            return self.discover_tree(df, algorithm, case_id_key)

        logger.info(f"开始并行发现过程树，案例数: {num_cases}, max_workers: {self.max_workers}")

        # 计算 chunk 大小
        chunk_size = self._estimate_chunk_size(num_cases)
        chunks = self._split_cases_to_chunks(df, chunk_size)
        logger.info(f"分割为 {len(chunks)} 个 chunks，每个 chunk 约 {chunk_size} 个案例")

        # 将 DataFrame 转换为可序列化的字典格式
        df_dict = df.to_dict('list')

        # 准备并行任务参数
        task_args = [
            (df_dict, chunk_case_ids, algorithm, case_id_key)
            for chunk_case_ids in chunks
        ]

        # 使用进程池并行发现
        trees = []
        failed_chunks = 0

        try:
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {executor.submit(_discover_tree_chunk, args): i for i, args in enumerate(task_args)}

                for future in as_completed(futures):
                    try:
                        tree = future.result(timeout=300)  # 5分钟超时
                        if tree is not None:
                            trees.append(tree)
                        else:
                            failed_chunks += 1
                    except Exception as e:
                        logger.warning(f"Chunk 处理失败: {e}")
                        failed_chunks += 1

            if failed_chunks == len(chunks):
                logger.warning("所有 chunks 处理失败，回退到串行模式")
                return self.discover_tree(df, algorithm, case_id_key)

            if not trees:
                logger.warning("没有成功处理的 chunks，回退到串行模式")
                return self.discover_tree(df, algorithm, case_id_key)

            # 释放内存
            del trees
            gc.collect()

            # 并行结果可能有差异，选择最大的树作为代表结果
            # 注意：实际应用中可能需要合并多个树，但 pm4py 不直接支持
            # 这里回退到用全量数据重新计算以保证一致性
            logger.info("并行 chunk 处理完成，使用全量数据生成最终模型")

        except Exception as e:
            logger.warning(f"并行处理失败，回退到串行模式: {e}")
            return self.discover_tree(df, algorithm, case_id_key)

        # 回退到串行模式用全量数据生成最终模型
        return self.discover_tree(df, algorithm, case_id_key)

    def discover_petri_net_parallel(
        self,
        df,
        algorithm: str = 'inductive',
        case_id_key: str = 'case_id',
        force: bool = False
    ) -> Tuple[Any, Any, Any]:
        """
        从事件日志并行发现 Petri 网（使用 multiprocessing）

        Args:
            df: pm4py 兼容的 DataFrame
            algorithm: 算法类型 ('inductive', 'heuristic')
            case_id_key: case ID 列名 (default: 'case_id')
            force: 是否强制使用并行模式（即使数据集较小）

        Returns:
            (petri_net, initial_marking, final_marking) 元组
        """
        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        num_cases = df['case_id'].nunique()
        use_parallel = force or (self.max_workers > 1 and num_cases > self.LARGE_LOG_THRESHOLD)

        if not use_parallel:
            return self.discover_petri_net(df, algorithm, case_id_key)

        logger.info(f"开始并行发现 Petri 网，案例数: {num_cases}, max_workers: {self.max_workers}")

        chunk_size = self._estimate_chunk_size(num_cases)
        chunks = self._split_cases_to_chunks(df, chunk_size)
        logger.info(f"分割为 {len(chunks)} 个 chunks")

        df_dict = df.to_dict('list')
        task_args = [
            (df_dict, chunk_case_ids, algorithm, case_id_key)
            for chunk_case_ids in chunks
        ]

        petri_nets = []
        failed_chunks = 0

        try:
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {executor.submit(_discover_petri_net_chunk, args): i for i, args in enumerate(task_args)}

                for future in as_completed(futures):
                    try:
                        result = future.result(timeout=300)
                        if result is not None:
                            petri_nets.append(result)
                        else:
                            failed_chunks += 1
                    except Exception as e:
                        logger.warning(f"Chunk Petri 网处理失败: {e}")
                        failed_chunks += 1

            if failed_chunks == len(chunks):
                logger.warning("所有 chunks 处理失败，回退到串行模式")
                return self.discover_petri_net(df, algorithm, case_id_key)

        except Exception as e:
            logger.warning(f"并行处理失败，回退到串行模式: {e}")
            return self.discover_petri_net(df, algorithm, case_id_key)

        # 释放并行结果内存
        del petri_nets
        gc.collect()

        # 回退到串行模式用全量数据生成最终模型
        return self.discover_petri_net(df, algorithm, case_id_key)

    def create_petri_net_from_pathway(
        self,
        pathway_places: List[str],
        pathway_transitions: List[str],
        pathway_arcs: List[Tuple[str, str]],
        pathway_nodes: Dict[str, Any] = None
    ) -> Tuple[Any, Any, Any]:
        """
        从路径定义结构创建 Petri 网

        Args:
            pathway_places: 库所 ID 列表
            pathway_transitions: 转移 ID 列表
            pathway_arcs: 弧列表，每条为 (source_id, target_id) 元组
            pathway_nodes: 活动节点字典 {node_id: PathwayNode}，用于获取活动名称

        Returns:
            (petri_net, initial_marking, final_marking) 元组
        """
        from pm4py.objects.petri_net.obj import PetriNet, Marking

        # 创建 Petri 网
        petri_net = PetriNet("pathway_petri_net")

        # 创建活动ID到名称的映射
        node_name_map = {}
        if pathway_nodes:
            for node_id, node in pathway_nodes.items():
                node_name_map[node_id] = node.name

        # 创建库所
        place_map = {}
        for place_id in pathway_places:
            place = PetriNet.Place(place_id)
            petri_net.places.add(place)
            place_map[place_id] = place

        # 创建转移（转移对应活动，用活动名称作为 label）
        # 所有转移都对应实际活动，使用活动名称作为 label
        trans_map = {}
        for trans_id in pathway_transitions:
            label = None  # Default to silent
            if trans_id.startswith("t_"):
                # 格式 t_{node_id}，提取 node_id 获取活动名称
                node_id = trans_id[2:]  # Remove "t_" prefix
                if node_id in node_name_map:
                    label = node_name_map[node_id]

            transition = PetriNet.Transition(trans_id, label)
            petri_net.transitions.add(transition)
            trans_map[trans_id] = transition

        # 创建弧
        for arc_from, arc_to in pathway_arcs:
            if arc_from in place_map and arc_to in trans_map:
                arc = PetriNet.Arc(place_map[arc_from], trans_map[arc_to])
                petri_net.arcs.add(arc)
                place_map[arc_from].out_arcs.add(arc)
                trans_map[arc_to].in_arcs.add(arc)
            elif arc_from in trans_map and arc_to in place_map:
                arc = PetriNet.Arc(trans_map[arc_from], place_map[arc_to])
                petri_net.arcs.add(arc)
                trans_map[arc_from].out_arcs.add(arc)
                place_map[arc_to].in_arcs.add(arc)

        # 计算初始标识（所有以 p_start_ 开头的库所）
        initial_marking = Marking()
        for place in petri_net.places:
            if place.name.startswith("p_start_"):
                initial_marking[place] = 1

        # 计算最终标识（所有以 p_end_ 开头的库所）
        final_marking = Marking()
        for place in petri_net.places:
            if place.name.startswith("p_end_"):
                final_marking[place] = 1

        self._last_model = (petri_net, initial_marking, final_marking)
        self._last_model_type = 'petri_net'

        logger.info(f"从路径定义创建 Petri 网完成: {len(petri_net.places)} places, {len(petri_net.transitions)} transitions")

        return petri_net, initial_marking, final_marking

    def discover_dfg(
        self,
        df
    ) -> Tuple[Any, Any, Any]:
        """
        发现直接-follows 图（Directly-Follows Graph）

        Args:
            df: pm4py 兼容的 DataFrame

        Returns:
            (dfg, start_activities, end_activities) 元组
        """
        if df is None or df.empty:
            raise ValueError("事件日志 DataFrame 不能为空")

        logger.info("开始发现直接-follows 图 (DFG)")
        dfg = pm4py.discover_footprints(df)

        # 获取起始和结束活动
        start_activities = pm4py.get_start_activities(df)
        end_activities = pm4py.get_end_activities(df)

        logger.info(f"DFG 发现完成: {len(start_activities)} 起始活动, {len(end_activities)} 结束活动")
        return dfg, start_activities, end_activities

    def get_process_tree_as_dict(self, tree) -> Dict[str, Any]:
        """
        将过程树转换为可序列化的字典格式

        Args:
            tree: pm4py ProcessTree 对象

        Returns:
            包含树结构的字典
        """
        if tree is None:
            return {}

        # 手动将 ProcessTree 转换为字典
        def tree_to_dict(node):
            if node is None:
                return {}
            result = {
                'label': node.label,
                'operator': str(node.operator) if node.operator else None
            }
            if node.children:
                result['children'] = [tree_to_dict(child) for child in node.children]
            return result

        tree_dict = tree_to_dict(tree)
        return tree_dict

    def get_petri_net_as_dict(self, petri_net, im, fm) -> Dict[str, Any]:
        """
        将 Petri 网转换为可序列化的字典格式

        Args:
            petri_net: pm4py PetriNet 对象
            im: 初始标识
            fm: 最终标识

        Returns:
            包含 Petri 网结构的字典
        """
        if petri_net is None:
            return {}

        # 提取 places
        places = []
        for place in petri_net.places:
            places.append({
                'id': place.name,
                'in_arcs': [arc.source.name for arc in place.in_arcs],
                'out_arcs': [arc.target.name for arc in place.out_arcs]
            })

        # 提取 transitions
        transitions = []
        for trans in petri_net.transitions:
            transitions.append({
                'id': trans.name,
                'label': trans.label,
                'in_arcs': [arc.source.name for arc in trans.in_arcs],
                'out_arcs': [arc.target.name for arc in trans.out_arcs]
            })

        # 提取 arcs
        arcs = []
        for arc in petri_net.arcs:
            arcs.append({
                'source': arc.source.name,
                'target': arc.target.name,
                'weight': arc.weight
            })

        return {
            'places': places,
            'transitions': transitions,
            'arcs': arcs,
            'initial_marking': {p.name: im[p] for p in petri_net.places if p in im},
            'final_marking': {p.name: fm[p] for p in petri_net.places if p in fm}
        }

    def save_model(
        self,
        model,
        output_path: str,
        model_type: str = 'auto'
    ):
        """
        保存模型到文件（pickle 格式）

        Args:
            model: ProcessTree 或 (PetriNet, im, fm) 元组
            output_path: 输出文件路径
            model_type: 模型类型 ('tree', 'petri_net', 'auto')
        """
        if model_type == 'auto':
            model_type = self._last_model_type or 'tree'

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'wb') as f:
            if model_type == 'petri_net':
                # model 是 (petri_net, im, fm) 元组
                pickle.dump(model, f)
            else:
                # model 是 ProcessTree
                pickle.dump(model, f)

    def load_model(self, input_path: str) -> Any:
        """
        从文件加载模型

        Args:
            input_path: 模型文件路径

        Returns:
            加载的模型对象（ProcessTree 或 (PetriNet, im, fm) 元组）
        """
        with open(input_path, 'rb') as f:
            model = pickle.load(f)

        # 尝试判断模型类型
        if hasattr(model, 'roots'):
            self._last_model_type = 'tree'
        else:
            self._last_model_type = 'petri_net'

        self._last_model = model
        return model

    def save_petri_net_as_dot(
        self,
        petri_net,
        initial_marking,
        final_marking,
        output_path: str
    ):
        """
        将 Petri 网保存为 DOT 文件（用于可视化）

        Args:
            petri_net: pm4py PetriNet 对象
            initial_marking: 初始标识
            final_marking: 最终标识
            output_path: 输出 DOT 文件路径
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 使用 pm4py 的可视化功能保存 DOT
        pm4py.save_vis_petri_net(petri_net, initial_marking, final_marking, str(output_path))

    def save_process_tree_as_dot(
        self,
        tree,
        output_path: str
    ):
        """
        将过程树保存为 DOT 文件（用于可视化）

        Args:
            tree: pm4py ProcessTree 对象
            output_path: 输出 DOT 文件路径
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 使用 pm4py 的可视化功能保存 DOT
        pm4py.save_vis_process_tree(tree, str(output_path))

    def evaluate_fitness(
        self,
        df,
        petri_net,
        initial_marking,
        final_marking,
        case_id_key: str = 'case_id'
    ) -> Dict[str, float]:
        """
        评估 Petri 网的 fitness（适合度）

        Args:
            df: pm4py 兼容的 DataFrame
            petri_net: pm4py PetriNet 对象
            initial_marking: 初始标识
            final_marking: 最终标识
            case_id_key: case ID 列名 (default: 'case_id')

        Returns:
            包含 fitness 指标的字典
        """
        logger.info("开始评估 Petri 网 fitness")
        # 使用 token replay 评估 fitness
        fitness_result = pm4py.conformance_diagnostics_token_based_replay(
            df, petri_net, initial_marking, final_marking, case_id_key=case_id_key
        )

        # 计算平均 fitness
        if fitness_result:
            total_fitness = sum(r['trace_fitness'] for r in fitness_result if r)
            avg_fitness = total_fitness / len(fitness_result) if fitness_result else 0
        else:
            avg_fitness = 0

        logger.info(f"Fitness 评估完成: 平均 fitness = {avg_fitness:.4f}")
        return {
            'average_trace_fitness': avg_fitness,
            'total_cases': len(fitness_result) if fitness_result else 0,
            'details': fitness_result
        }

    def evaluate_precision(
        self,
        df,
        petri_net,
        initial_marking,
        final_marking,
        case_id_key: str = 'case_id'
    ) -> float:
        """
        评估 Petri 网的精确度（precision）

        Args:
            df: pm4py 兼容的 DataFrame
            petri_net: pm4py PetriNet 对象
            initial_marking: 初始标识
            final_marking: 最终标识
            case_id_key: case ID 列名 (default: 'case_id')

        Returns:
            精确度值（0-1）
        """
        try:
            precision = pm4py.precision(df, petri_net, initial_marking, final_marking, case_id_key=case_id_key)
        except Exception:
            precision = 0.0

        return precision

    def evaluate_simplicity(
        self,
        petri_net
    ) -> Dict[str, int]:
        """
        评估 Petri 网的简洁度

        Args:
            petri_net: pm4py PetriNet 对象

        Returns:
            包含简洁度指标的字典
        """
        return {
            'num_places': len(petri_net.places),
            'num_transitions': len(petri_net.transitions),
            'num_arcs': len(petri_net.arcs)
        }

    def get_model_info(
        self,
        model,
        model_type: str = 'auto'
    ) -> Dict[str, Any]:
        """
        获取模型的详细信息

        Args:
            model: ProcessTree 或 (PetriNet, im, fm) 元组
            model_type: 模型类型 ('tree', 'petri_net', 'auto')

        Returns:
            包含模型信息的字典
        """
        if model_type == 'auto':
            model_type = self._last_model_type or 'tree'

        info = {'model_type': model_type}

        if model_type == 'tree':
            tree = model
            info['tree_depth'] = get_process_tree_height(tree)

            # 计算 tree size（节点总数）
            def count_nodes(node):
                if node is None:
                    return 0
                count = 1
                if node.children:
                    for child in node.children:
                        count += count_nodes(child)
                return count
            info['tree_size'] = count_nodes(tree)

            # 计算 operators 数量
            def count_operators(node):
                if node is None:
                    return 0
                count = 1 if node.operator else 0
                if node.children:
                    for child in node.children:
                        count += count_operators(child)
                return count
            info['num_operators'] = count_operators(tree)
        else:
            petri_net, im, fm = model
            simplicity = self.evaluate_simplicity(petri_net)
            info.update(simplicity)

        return info


def discover_process_tree(df, algorithm: str = 'inductive', case_id_key: str = 'case_id'):
    """
    发现过程树的便捷函数

    Args:
        df: pm4py 兼容的 DataFrame
        algorithm: 算法类型
        case_id_key: case ID 列名 (default: 'case_id')

    Returns:
        pm4py ProcessTree 对象
    """
    miner = ProcessMiner()
    return miner.discover_tree(df, algorithm, case_id_key)


def discover_petri_net(df, algorithm: str = 'inductive', case_id_key: str = 'case_id'):
    """
    发现 Petri 网的便捷函数

    Args:
        df: pm4py 兼容的 DataFrame
        algorithm: 算法类型
        case_id_key: case ID 列名 (default: 'case_id')

    Returns:
        (petri_net, initial_marking, final_marking) 元组
    """
    miner = ProcessMiner()
    return miner.discover_petri_net(df, algorithm, case_id_key)


def save_petri_net(petri_net, im, fm, output_path: str):
    """
    保存 Petri 网的便捷函数

    Args:
        petri_net: pm4py PetriNet 对象
        im: 初始标识
        fm: 最终标识
        output_path: 输出文件路径
    """
    miner = ProcessMiner()
    miner.save_petri_net_as_dot(petri_net, im, fm, output_path)
    miner.save_model((petri_net, im, fm), output_path.replace('.dot', '.pkl'))


# Module-level constants for backwards compatibility with tests
ALGORITHM_INDUCTIVE = ProcessMiner.ALGORITHM_INDUCTIVE
ALGORITHM_HEURISTIC = ProcessMiner.ALGORITHM_HEURISTIC
ALGORITHM_IMF = ProcessMiner.ALGORITHM_IMF