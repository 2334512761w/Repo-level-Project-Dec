#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
增强版自动代码修复系统 v3.0 - 支持运行时错误修复
解决编译成功后的运行时异常问题的完整解决方案

主要新增功能：
1. 运行时错误捕获和分析
2. 程序自动启动和测试
3. 运行时错误的智能修复
4. 编译+运行的完整验证循环
5. 针对不同项目的定制化启动命令
"""

import os
import subprocess
import json
import re
import time
import platform
from typing import List, Dict, Tuple, Optional
from pathlib import Path
from datetime import datetime
from openai import OpenAI


class ProgramRunner:
    """
    程序运行器类
    
    这个类就像一个专业的测试工程师，负责启动程序并监控运行状态。
    它能够捕获各种运行时异常，并为后续的错误分析提供详细信息。
    """
    
    def __init__(self, project_path: str, project_name: str, debug_mode: bool = True):
        self.project_path = Path(project_path)
        self.project_name = project_name
        self.debug_mode = debug_mode
        
        # 定义不同项目的启动配置
        # 这就像为不同的机器准备不同的启动程序
        self.run_configs = {
            "ENRE-python": {
                "jar_file": "./target/enre-python-executable.jar",
                "args": ["python", "CodeT-main", "null", "CodeT-main"],
                "timeout": 60,  # 60秒超时
                "description": "Python代码分析工具"
            },
            "ENRE-go": {
                "jar_file": "./target/ENRE-go-executable.jar", 
                "args": ["./go-coap-master", "./go-coap-master"],
                "timeout": 60,  # 60秒超时
                "description": "Go代码分析工具"
            }
        }
        
        if debug_mode:
            self.debug_dir = self.project_path.parent / "debug_logs"
            self.debug_dir.mkdir(exist_ok=True)
    
    def _save_run_debug_info(self, stage: str, content: str, additional_info: dict = None):
        """
        保存运行调试信息
        
        这个方法专门记录程序运行过程中的详细信息，
        帮助我们理解运行时问题的根本原因。
        """
        if not self.debug_mode:
            return
            
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        filename = f"{self.debug_dir}/runtime_{stage}_{timestamp}.txt"
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"=== RUNTIME {stage.upper()} DEBUG INFO ===\n")
                f.write(f"时间: {datetime.now().isoformat()}\n")
                f.write(f"项目: {self.project_name}\n")
                f.write(f"阶段: {stage}\n\n")
                
                if additional_info:
                    f.write("=== 运行环境信息 ===\n")
                    for key, value in additional_info.items():
                        f.write(f"{key}: {value}\n")
                    f.write("\n")
                
                f.write("=== 运行详情 ===\n")
                f.write(content)
                f.write("\n\n=== END ===\n")
            
            print(f" 运行时 {stage} 信息已记录到: {filename}")
            
        except Exception as e:
            print(f" 保存运行调试信息失败: {e}")
    
    def test_program_execution(self) -> Tuple[bool, str, Optional[str]]:
        """
        测试程序执行
        
        这个方法就像一个细心的质检员，不仅要确保程序能启动，
        还要监控运行过程中的各种异常情况。
        
        特别注意路径处理：确保所有路径都是绝对路径，避免相对路径导致的混淆。
        
        返回：
        - success: 是否成功运行
        - output: 程序的完整输出（包括错误）
        - error_type: 如果失败，错误的类型分类
        """
        if self.project_name not in self.run_configs:
            error_msg = f"未知的项目类型: {self.project_name}"
            print(f" {error_msg}")
            return False, error_msg, "CONFIG_ERROR"
        
        config = self.run_configs[self.project_name]
        jar_file = config["jar_file"]
        args = config["args"]
        timeout = config["timeout"]
        
        print(f" 启动 {config['description']}...")
        
        # 关键改进：确保使用绝对路径
        # 这就像确保我们有完整的邮政地址，而不是相对位置描述
        absolute_project_path = Path(self.project_path).resolve()
        print(f" 工作目录: {absolute_project_path}")
        print(f" JAR文件: {jar_file}")
        print(f" 参数: {' '.join(args)}")
        
        # 验证JAR文件是否存在 - 使用绝对路径进行检查
        jar_path = absolute_project_path / jar_file.replace("./", "")
        
        # 初始化环境信息，防止变量未定义错误
        # 这里记录了所有重要的路径信息，便于调试
        env_info = {
            "原始项目路径": str(self.project_path),
            "绝对项目路径": str(absolute_project_path),
            "期望JAR路径": str(jar_path),
            "JAR文件": jar_file,
            "Java版本": self._get_java_version(),
            "完整命令": f"java -jar {jar_file} {' '.join(args)}",
            "超时设置": f"{timeout}秒",
            "操作系统": platform.system()
        }
        
        # 验证绝对路径是否存在
        if not absolute_project_path.exists():
            error_msg = f"项目目录不存在: {absolute_project_path}"
            print(f" {error_msg}")
            print(f" 原始路径: {self.project_path}")
            print(f" 解析后的绝对路径: {absolute_project_path}")
            
            self._save_run_debug_info("project_dir_not_found", error_msg, {
                **env_info,
                "目录存在": False
            })
            return False, error_msg, "PROJECT_DIR_NOT_FOUND"
        
        print(f" 项目目录验证成功: {absolute_project_path}")
        
        # 检查JAR文件是否存在
        if not jar_path.exists():
            error_msg = f"JAR文件不存在: {jar_path}"
            print(f" {error_msg}")
            print(f" 当前工作目录: {os.getcwd()}")
            print(f" 项目绝对路径: {absolute_project_path}")
            print(f" 期望JAR路径: {jar_path}")
            
            # 列出target目录的内容，帮助诊断问题
            target_dir = absolute_project_path / "target"
            if target_dir.exists():
                target_contents = list(target_dir.glob("*"))
                print(f" target目录内容: {[f.name for f in target_contents]}")
                env_info["target目录内容"] = [f.name for f in target_contents]
            else:
                print(f" target目录不存在: {target_dir}")
                env_info["target目录存在"] = False
            
            self._save_run_debug_info("jar_not_found", error_msg, {
                **env_info,
                "JAR文件存在": False,
                "项目配置": str(config)
            })
            return False, error_msg, "JAR_NOT_FOUND"
        
        # 如果JAR文件存在，添加文件大小信息
        try:
            jar_size = jar_path.stat().st_size
            env_info["JAR文件大小"] = f"{jar_size} 字节"
            print(f" JAR文件验证成功: {jar_size} 字节")
        except Exception as e:
            print(f" 无法获取JAR文件大小: {e}")
            env_info["JAR文件大小"] = f"无法获取: {e}"
        
        try:
            # 保存当前目录，确保能够恢复
            original_dir = os.getcwd()
            original_dir_abs = Path(original_dir).resolve()
            
            # 关键修复：使用绝对路径进行目录切换
            # 这确保了无论当前在哪个目录，都能准确找到目标位置
            print(f" 切换工作目录: {original_dir_abs} → {absolute_project_path}")
            os.chdir(str(absolute_project_path))  # 明确转换为字符串
            
            # 验证切换后的工作目录
            current_dir = Path(os.getcwd()).resolve()
            print(f" 当前工作目录: {current_dir}")
            
            # 确认目录切换成功
            if current_dir != absolute_project_path:
                error_msg = f"工作目录切换失败: 期望 {absolute_project_path}, 实际 {current_dir}"
                print(f" {error_msg}")
                os.chdir(str(original_dir_abs))
                self._save_run_debug_info("dir_switch_failed", error_msg, env_info)
                return False, error_msg, "DIR_SWITCH_FAILED"
            
            # 在新的工作目录下再次验证JAR文件（使用相对路径）
            relative_jar_path = Path(jar_file.replace("./", ""))
            if not relative_jar_path.exists():
                os.chdir(str(original_dir_abs))
                error_msg = f"在项目目录下找不到JAR文件: {relative_jar_path}"
                print(f" {error_msg}")
                print(f" 相对路径: {relative_jar_path}")
                print(f" 绝对路径: {relative_jar_path.resolve()}")
                
                # 列出当前目录内容
                current_contents = list(Path(".").glob("*"))
                print(f" 当前目录内容: {[f.name for f in current_contents]}")
                
                self._save_run_debug_info("jar_not_found_relative", error_msg, {
                    **env_info,
                    "相对JAR路径": str(relative_jar_path),
                    "绝对JAR路径": str(relative_jar_path.resolve()),
                    "当前目录内容": [f.name for f in current_contents]
                })
                return False, error_msg, "JAR_NOT_FOUND"
            
            # 构建完整的运行命令
            full_command = ["java", "-jar", jar_file] + args
            print(f"🔧 执行命令: {' '.join(full_command)}")
            
            # 执行程序 - 使用绝对路径确保一致性
            start_time = time.time()
            result = subprocess.run(
                full_command,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(absolute_project_path)  # 明确使用绝对路径
            )
            execution_time = time.time() - start_time
            
            # 恢复原始工作目录
            os.chdir(str(original_dir_abs))
            
            # 整理输出信息
            output_parts = []
            if result.stdout:
                output_parts.append("=== 标准输出 ===")
                output_parts.append(result.stdout)
            if result.stderr:
                output_parts.append("=== 错误输出 ===")
                output_parts.append(result.stderr)
            
            full_output = "\n".join(output_parts) if output_parts else "无输出"
            
            # 分析执行结果
            success = result.returncode == 0
            error_type = None
            
            if not success:
                error_type = self._classify_runtime_error(result.stderr or result.stdout or "")
                print(f" 程序运行失败 (返回码: {result.returncode})")
                print(f" 错误类型: {error_type}")
            else:
                print(f" 程序运行成功")
            
            # 保存详细的运行信息
            run_info = {
                **env_info,
                "执行时间": f"{execution_time:.2f}秒",
                "返回码": result.returncode,
                "成功状态": success,
                "错误类型": error_type or "无",
                "输出长度": len(full_output),
                "工作目录切换": f"{original_dir_abs} → {absolute_project_path}"
            }
            
            self._save_run_debug_info("execution", full_output, run_info)
            
            print(f" 执行时间: {execution_time:.2f}秒")
            
            return success, full_output, error_type
            
        except subprocess.TimeoutExpired as e:
            # 确保恢复工作目录
            try:
                os.chdir(str(original_dir_abs))
            except:
                pass
                
            timeout_msg = f"程序运行超时 ({timeout}秒)"
            print(f" {timeout_msg}")
            
            timeout_info = {
                **env_info,
                "超时原因": "程序运行时间过长",
                "可能问题": "死循环、等待输入、资源竞争等"
            }
            self._save_run_debug_info("timeout", timeout_msg, timeout_info)
            
            return False, timeout_msg, "TIMEOUT"
            
        except Exception as e:
            # 确保恢复工作目录
            try:
                os.chdir(str(original_dir_abs))
            except:
                pass
                
            exception_msg = f"程序运行异常: {e}"
            print(f" {exception_msg}")
            
            exception_info = {
                **env_info,
                "异常类型": type(e).__name__,
                "异常详情": str(e),
                "异常发生位置": "程序执行过程"
            }
            self._save_run_debug_info("exception", exception_msg, exception_info)
            
            return False, exception_msg, "EXECUTION_ERROR"
    
    def _get_java_version(self) -> str:
        """获取Java版本信息"""
        try:
            result = subprocess.run(
                ["java", "-version"],
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.stderr.split('\n')[0] if result.stderr else "未知版本"
        except:
            return "无法获取Java版本"
    
    def _classify_runtime_error(self, error_output: str) -> str:
        """
        分类运行时错误
        
        这个方法就像一个经验丰富的诊断专家，能够从错误信息中
        快速识别问题的类型，为后续的精准修复提供指导。
        """
        if not error_output:
            return "UNKNOWN"
        
        error_patterns = {
            "NULL_POINTER": [
                r"NullPointerException",
                r"java\.lang\.NullPointerException"
            ],
            "FILE_NOT_FOUND": [
                r"FileNotFoundException",
                r"No such file or directory"
            ],
            "CLASS_NOT_FOUND": [
                r"ClassNotFoundException",
                r"NoClassDefFoundError"
            ],
            "INDEX_OUT_OF_BOUNDS": [
                r"IndexOutOfBoundsException",
                r"ArrayIndexOutOfBoundsException"
            ],
            "ILLEGAL_ARGUMENT": [
                r"IllegalArgumentException",
                r"NumberFormatException"
            ],
            "IO_ERROR": [
                r"IOException",
                r"AccessDeniedException"
            ],
            "PARSING_ERROR": [
                r"ParseException",
                r"JsonParseException",
                r"SAXException"
            ]
        }
        
        for error_type, patterns in error_patterns.items():
            for pattern in patterns:
                if re.search(pattern, error_output, re.IGNORECASE):
                    return error_type
        
        return "UNKNOWN"


class EnhancedDeepSeekClient:
    """
    增强版DeepSeek API客户端类 - 现在支持运行时错误分析
    
    在原有编译错误分析基础上，新增了运行时错误的专门分析能力。
    运行时错误往往更复杂，需要更深入的代码逻辑理解。
    """
    
    def __init__(self, api_key: str, debug_mode: bool = True):
        self.client = OpenAI(
            api_key=api_key, 
            base_url="https://api.deepseek.com"
        )
        self.messages = []
        self.debug_mode = debug_mode
        
        if self.debug_mode:
            self.debug_dir = "debug_logs"
            os.makedirs(self.debug_dir, exist_ok=True)
            print(f" 调试日志将保存到: {self.debug_dir}/")
    
    def _save_debug_info(self, stage: str, content: str, additional_info: dict = None):
        """保存调试信息到文件"""
        if not self.debug_mode:
            return
            
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        filename = f"{self.debug_dir}/{stage}_{timestamp}.txt"
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"=== {stage.upper()} DEBUG INFO ===\n")
                f.write(f"时间: {datetime.now().isoformat()}\n")
                f.write(f"阶段: {stage}\n\n")
                
                if additional_info:
                    f.write("=== 元数据信息 ===\n")
                    for key, value in additional_info.items():
                        f.write(f"{key}: {value}\n")
                    f.write("\n")
                
                f.write("=== 主要内容 ===\n")
                f.write(content)
                f.write("\n\n=== END ===\n")
            
            print(f" {stage} 信息已记录到: {filename}")
            
        except Exception as e:
            print(f" 保存调试信息失败: {e}")
    
    def analyze_runtime_error(self, runtime_error: str, error_type: str, 
                            project_structure: str, project_name: str) -> Dict[str, List[str]]:
        """
        分析运行时错误
        
        这个方法专门处理运行时异常，它需要比编译错误更深入的分析，
        因为运行时问题往往涉及到程序逻辑、数据流、对象生命周期等复杂问题。
        """
        # 根据错误类型提供专门的分析指导
        error_analysis_guides = {
            "NULL_POINTER": """
重点关注：
- 对象初始化是否完整
- 方法调用前是否进行了null检查
- 集合或数组访问前是否验证了大小
- 外部依赖（文件、网络资源）是否可用
            """,
            "FILE_NOT_FOUND": """
重点关注：
- 文件路径是否正确（绝对路径vs相对路径）
- 文件是否存在于预期位置
- 权限问题
- 资源文件是否正确打包
            """,
            "CLASS_NOT_FOUND": """
重点关注：
- 类路径配置
- 依赖jar包是否包含
- 包名和类名是否正确
- 动态加载的类是否存在
            """,
            "UNKNOWN": """
重点关注：
- 仔细分析异常堆栈跟踪
- 查看异常发生的具体位置
- 分析可能的逻辑错误
- 检查输入数据的有效性
            """
        }
        
        guide = error_analysis_guides.get(error_type, error_analysis_guides["UNKNOWN"])
        
        prompt = f"""
作为Java运行时错误诊断专家，请分析以下运行时异常并确定需要修改的文件。

项目信息：
- 项目名称: {project_name}
- 错误类型: {error_type}

项目结构：
{project_structure}

运行时错误信息：
{runtime_error}

{guide}

分析指导：
1. 运行时错误通常比编译错误更复杂，需要深入理解程序逻辑
2. 重点关注异常堆栈跟踪中的具体行号和方法调用链
3. 考虑数据流、对象生命周期、资源管理等方面
4. NullPointerException往往需要添加防御性编程代码
5. 文件操作错误可能需要改进路径处理或添加错误处理
6. 要考虑修复对其他模块可能产生的影响

请严格按照以下格式输出：

1.需要修改的文件：
src/main/java/package/Class1.java
src/main/java/package/Class2.java

2.需要添加的文件：
src/main/java/package/NewClass1.java
src/main/java/package/NewClass2.java

注意：
- 运行时错误的修复可能涉及多个相关文件
- 如果不需要添加新文件，请在第2部分下留空
- 每行只输出一个完整的文件路径
- 重点关注异常发生的源文件及其相关依赖
"""
        
        try:
            debug_info = {
                "项目名称": project_name,
                "错误类型": error_type,
                "错误信息长度": len(runtime_error),
                "项目结构长度": len(project_structure),
                "提示词长度": len(prompt)
            }
            self._save_debug_info("runtime_analysis_request", prompt, debug_info)
            
            self.messages = [{"role": "user", "content": prompt}]
            
            response = self.client.chat.completions.create(
                model="deepseek-reasoner",
                messages=self.messages
            )
            
            result = response.choices[0].message.content
            
            response_info = {
                "响应长度": len(result),
                "模型": "deepseek-reasoner",
                "错误类型": error_type
            }
            self._save_debug_info("runtime_analysis_response", result, response_info)
            
            parsed_result = self._parse_file_analysis(result)
            
            final_info = {
                "修改文件数量": len(parsed_result.get("modify", [])),
                "添加文件数量": len(parsed_result.get("add", [])),
                "分析类型": "运行时错误"
            }
            self._save_debug_info("runtime_analysis_parsed", 
                                json.dumps(parsed_result, indent=2, ensure_ascii=False), 
                                final_info)
            
            return parsed_result
            
        except Exception as e:
            error_info = {
                "错误类型": type(e).__name__,
                "错误消息": str(e),
                "分析类型": "运行时错误"
            }
            self._save_debug_info("runtime_analysis_error", f"运行时错误分析失败: {e}", error_info)
            print(f"运行时错误分析失败: {e}")
            return {"modify": [], "add": []}
    
    def fix_runtime_error(self, runtime_error: str, error_type: str, 
                         file_contents: Dict[str, str], project_name: str) -> Dict[str, any]:
        """
        修复运行时错误
        
        这个方法专门处理运行时异常的修复，它需要生成更加健壮的代码，
        包含适当的错误处理、null检查、资源管理等防御性编程实践。
        """
        # 根据错误类型提供专门的修复指导
        fix_guides = {
            "NULL_POINTER": """
修复指导：
- 在使用对象前添加null检查
- 确保对象正确初始化
- 使用Optional类来处理可能为null的值
- 添加防御性编程代码
- 检查方法参数和返回值
            """,
            "FILE_NOT_FOUND": """
修复指导：
- 使用相对路径或配置化的路径
- 添加文件存在性检查
- 改进错误处理和用户提示
- 考虑使用资源文件
- 添加路径规范化处理
            """,
            "CLASS_NOT_FOUND": """
修复指导：
- 检查类路径和包名
- 确保依赖正确配置
- 添加类加载异常处理
- 使用反射时添加异常捕获
            """,
            "INDEX_OUT_OF_BOUNDS": """
修复指导：
- 在访问数组/集合前检查边界
- 添加size()或length检查
- 使用安全的访问方法
- 改进循环边界条件
            """,
            "UNKNOWN": """
修复指导：
- 仔细分析异常堆栈
- 添加适当的try-catch块
- 改进错误日志记录
- 增强输入验证
            """
        }
        
        guide = fix_guides.get(error_type, fix_guides["UNKNOWN"])
        
        # 构建上下文信息
        context_parts = [f"运行时错误信息：\n{runtime_error}\n"]
        context_parts.append(f"错误类型：{error_type}\n")
        context_parts.append(f"项目名称：{project_name}\n")
        
        # 组织文件内容
        for file_path, content in file_contents.items():
            context_parts.append(f"文件：{file_path}\n{content}\n")
        
        full_context = "\n".join(context_parts)
        
        prompt = f"""
作为Java运行时错误修复专家，请基于以下运行时异常和文件内容，提供完整的修复方案。

{full_context}

{guide}

运行时错误修复要求：
1. 必须修复导致异常的根本原因
2. 添加适当的错误处理和防御性编程代码
3. 确保修复后的代码更加健壮和稳定
4. 保持原有功能逻辑不变
5. 添加必要的日志记录以便后续调试
6. 考虑边界条件和异常情况

请严格按照以下JSON格式输出修复方案：

```json
{{
    "analysis": "详细的错误分析，说明错误的根本原因和修复策略",
    "add_files": {{
        "src/main/java/package/NewClass1.java": "完整的新文件内容，包含package声明、import语句和完整的类定义"
    }},
    "modify_files": {{
        "src/main/java/package/ExistingClass1.java": "修改后的完整文件内容，包含错误修复和防御性编程代码"
    }}
}}
```

重要要求：
1. 必须输出有效的JSON格式
2. 修复方案必须包含具体的错误处理代码
3. 对于NullPointerException，必须添加null检查
4. 对于文件操作错误，必须添加路径检查和异常处理
5. 保持代码风格和项目结构一致
6. 确保修复后能够正常编译和运行
"""
        
        try:
            debug_info = {
                "项目名称": project_name,
                "错误类型": error_type,
                "文件数量": len(file_contents),
                "文件列表": list(file_contents.keys()),
                "提示词长度": len(prompt),
                "上下文总长度": len(full_context)
            }
            self._save_debug_info("runtime_fix_request", prompt, debug_info)
            
            fix_messages = [{"role": "user", "content": prompt}]
            
            response = self.client.chat.completions.create(
                model="deepseek-reasoner",
                messages=fix_messages
            )
            
            ai_response = response.choices[0].message.content
            
            response_info = {
                "响应长度": len(ai_response),
                "模型": "deepseek-reasoner",
                "错误类型": error_type,
                "包含json": "```json" in ai_response.lower()
            }
            self._save_debug_info("runtime_fix_response", ai_response, response_info)
            
            print(f" AI运行时修复响应长度: {len(ai_response)} 字符")
            
            # 解析修复方案
            parsed_result = self._parse_fix_solution_enhanced(ai_response)
            
            parse_info = {
                "添加文件数量": len(parsed_result.get("add", {})),
                "修改文件数量": len(parsed_result.get("modify", {})),
                "解析成功": bool(parsed_result.get("add") or parsed_result.get("modify")),
                "分析内容": parsed_result.get("analysis", "无"),
                "修复类型": "运行时错误"
            }
            self._save_debug_info("runtime_fix_parsed", 
                                json.dumps(parsed_result, indent=2, ensure_ascii=False), 
                                parse_info)
            
            return parsed_result
            
        except Exception as e:
            error_info = {
                "错误类型": type(e).__name__,
                "错误消息": str(e),
                "修复类型": "运行时错误"
            }
            self._save_debug_info("runtime_fix_error", f"运行时错误修复失败: {e}", error_info)
            print(f"运行时错误修复失败: {e}")
            return {"add": {}, "modify": {}}
    
    # 复用原有的编译错误相关方法
    def _extract_interface_dependencies(self, compile_error: str) -> List[str]:
        """从编译错误中提取接口依赖文件"""
        dependencies = []
        
        print(" 开始分析编译错误中的依赖关系...")
        
        interface_pattern = r'未覆盖(\w+\.\w+)中的抽象方法'
        interface_matches = re.findall(interface_pattern, compile_error)
        
        for match in interface_matches:
            package_class = match.split('.')
            if len(package_class) == 2:
                package_name, class_name = package_class
                interface_file = f"src/main/java/{package_name}/{class_name}.java"
                dependencies.append(interface_file)
                print(f"   识别接口依赖: {match} -> {interface_file}")
        
        if dependencies:
            print(f" 共识别出 {len(dependencies)} 个依赖文件")
        else:
            print(" 未识别出明确的依赖文件")
        
        return dependencies
    
    def analyze_error(self, compile_error: str, project_structure: str) -> Dict[str, List[str]]:
        """分析编译错误"""
        prompt = f"""
作为Java专家，请分析以下Maven编译错误，并基于项目结构确定需要修改和添加的文件。

项目结构：
{project_structure}

编译错误：
{compile_error}

请严格按照以下格式输出：
1.需要修改的文件：
src/main/java/package/ExistingClass1.java
src/main/java/package/ExistingClass2.java

2.需要添加的文件：
src/main/java/package/NewClass1.java
src/main/java/package/NewClass2.java

注意：
- "需要修改的文件"指现有文件需要更改内容
- "需要添加的文件"指需要创建全新的Java类文件
- 如果不需要添加新文件，请在第2部分下留空
- 每行只输出一个完整的文件路径
- 不要输出修改建议、注释或其他说明文字
"""
        
        try:
            debug_info = {
                "错误信息长度": len(compile_error),
                "项目结构长度": len(project_structure),
                "提示词长度": len(prompt)
            }
            self._save_debug_info("error_analysis_request", prompt, debug_info)
            
            self.messages = [{"role": "user", "content": prompt}]
            
            response = self.client.chat.completions.create(
                model="deepseek-reasoner",
                messages=self.messages
            )
            
            result = response.choices[0].message.content
            
            response_info = {
                "响应长度": len(result),
                "模型": "deepseek-reasoner"
            }
            self._save_debug_info("error_analysis_response", result, response_info)
            
            parsed_result = self._parse_file_analysis(result)
            
            # 智能依赖分析
            dependency_files = self._extract_interface_dependencies(compile_error)
            
            if dependency_files:
                print(f"🔗 自动添加 {len(dependency_files)} 个依赖文件到分析范围:")
                for dep_file in dependency_files:
                    if dep_file not in parsed_result["modify"]:
                        parsed_result["modify"].append(dep_file)
                        print(f"  + {dep_file}")
            
            enhanced_info = {
                "原始修改文件数量": len(parsed_result.get("modify", [])) - len(dependency_files),
                "自动添加依赖文件数量": len(dependency_files),
                "最终修改文件数量": len(parsed_result.get("modify", [])),
                "添加文件数量": len(parsed_result.get("add", []))
            }
            self._save_debug_info("error_analysis_enhanced", 
                                json.dumps(parsed_result, indent=2, ensure_ascii=False), 
                                enhanced_info)
            
            return parsed_result
            
        except Exception as e:
            error_info = {
                "错误类型": type(e).__name__,
                "错误消息": str(e)
            }
            self._save_debug_info("error_analysis_error", f"错误分析失败: {e}", error_info)
            print(f"错误分析失败: {e}")
            return {"modify": [], "add": []}
    
    def fix_code(self, compile_error: str, file_contents: Dict[str, str]) -> Dict[str, any]:
        """基于编译错误和文件内容生成修复方案"""
        context_parts = [f"编译错误：\n{compile_error}\n"]
        
        interface_files = []
        implementation_files = []
        other_files = []
        
        for file_path, content in file_contents.items():
            if "Interface" in file_path and "Impl" not in file_path:
                interface_files.append((file_path, content))
            elif "Impl" in file_path:
                implementation_files.append((file_path, content))
            else:
                other_files.append((file_path, content))
        
        if interface_files:
            context_parts.append("=== 接口定义文件 ===")
            for file_path, content in interface_files:
                context_parts.append(f"文件：{file_path}\n{content}\n")
        
        if implementation_files:
            context_parts.append("=== 实现类文件 ===")
            for file_path, content in implementation_files:
                context_parts.append(f"文件：{file_path}\n{content}\n")
        
        if other_files:
            context_parts.append("=== 其他相关文件 ===")
            for file_path, content in other_files:
                context_parts.append(f"文件：{file_path}\n{content}\n")
        
        full_context = "\n".join(context_parts)
        
        prompt = f"""
作为Java专家，请基于以下编译错误和相关文件内容，提供完整的修复方案。

{full_context}

特别注意：
- 如果错误涉及接口实现，请确保实现类正确实现了接口中的所有抽象方法
- 方法签名必须完全匹配，包括参数类型、返回类型和方法名
- 如果接口文件已提供，请仔细查看其中的抽象方法定义

请严格按照以下JSON格式输出修复方案，不要添加任何其他文字说明：

```json
{{
    "analysis": "简要的错误分析说明，特别说明接口实现方面的问题",
    "add_files": {{
        "src/main/java/package/NewClass1.java": "完整的新文件内容，包含package声明、import语句和完整的类定义",
        "src/main/java/package/NewClass2.java": "完整的新文件内容"
    }},
    "modify_files": {{
        "src/main/java/package/ExistingClass1.java": "修改后的完整文件内容，包含所有原有代码和修复",
        "src/main/java/package/ExistingClass2.java": "修改后的完整文件内容"
    }}
}}
```

重要要求：
1. 必须输出有效的JSON格式，不要添加解释文字
2. 所有文件内容必须是完整的Java类文件
3. 包含正确的package声明、import语句和完整的类定义
4. 如果不需要添加新文件，add_files设为空对象 {{}}
5. 确保所有语法正确，能够编译通过
6. 特别注意接口方法的正确实现
7. 在JSON代码块外不要添加任何其他内容
"""
        
        try:
            debug_info = {
                "文件数量": len(file_contents),
                "文件列表": list(file_contents.keys()),
                "接口文件数量": len(interface_files),
                "实现文件数量": len(implementation_files),
                "其他文件数量": len(other_files),
                "提示词长度": len(prompt),
                "上下文总长度": len(full_context)
            }
            self._save_debug_info("fix_request", prompt, debug_info)
            
            fix_messages = [{"role": "user", "content": prompt}]
            
            response = self.client.chat.completions.create(
                model="deepseek-reasoner",
                messages=fix_messages
            )
            
            ai_response = response.choices[0].message.content
            
            response_info = {
                "响应长度": len(ai_response),
                "模型": "deepseek-reasoner",
                "包含json": "```json" in ai_response.lower()
            }
            self._save_debug_info("fix_response", ai_response, response_info)
            
            print(f" AI响应长度: {len(ai_response)} 字符")
            if "```json" in ai_response.lower():
                print(" 响应包含JSON格式内容")
            else:
                print(" 响应可能不包含标准JSON格式")
            
            parsed_result = self._parse_fix_solution_enhanced(ai_response)
            
            parse_info = {
                "添加文件数量": len(parsed_result.get("add", {})),
                "修改文件数量": len(parsed_result.get("modify", {})),
                "解析成功": bool(parsed_result.get("add") or parsed_result.get("modify")),
                "分析内容": parsed_result.get("analysis", "无")
            }
            self._save_debug_info("fix_parsed", 
                                json.dumps(parsed_result, indent=2, ensure_ascii=False), 
                                parse_info)
            
            return parsed_result
            
        except Exception as e:
            error_info = {
                "错误类型": type(e).__name__,
                "错误消息": str(e)
            }
            self._save_debug_info("fix_error", f"代码修复过程中发生错误: {e}", error_info)
            print(f"代码修复失败: {e}")
            return {"add": {}, "modify": {}}
    
    # 以下是原有的解析方法，保持不变
    def _parse_file_analysis(self, response: str) -> Dict[str, List[str]]:
        """解析文件分析结果"""
        modify_files = []
        add_files = []
        
        lines = response.split('\n')
        current_section = None
        
        for line in lines:
            line = line.strip()
            
            if '需要修改的文件' in line or 'modify' in line.lower():
                current_section = 'modify'
                continue
            elif '需要添加的文件' in line or 'add' in line.lower():
                current_section = 'add'
                continue
            
            if not line or re.match(r'^\d+\.', line):
                continue
                
            if current_section and self._is_valid_java_file_path(line):
                if current_section == 'modify':
                    modify_files.append(line)
                elif current_section == 'add':
                    add_files.append(line)
        
        return {"modify": modify_files, "add": add_files}
    
    def _parse_fix_solution_enhanced(self, response: str) -> Dict[str, any]:
        """增强版修复方案解析器"""
        print(" 开始解析AI修复方案...")
        
        json_result = self._try_parse_json_format(response)
        if json_result and (json_result.get("add") or json_result.get("modify")):
            print(" JSON格式解析成功")
            return json_result
        
        text_result = self._try_parse_traditional_format(response)
        if text_result and (text_result.get("add") or text_result.get("modify")):
            print(" 传统文本格式解析成功")
            return text_result
        
        keyword_result = self._try_parse_by_patterns(response)
        if keyword_result and (keyword_result.get("add") or keyword_result.get("modify")):
            print(" 模式匹配解析成功")
            return keyword_result
        
        print(" 所有解析策略都未能提取有效内容")
        return {"add": {}, "modify": {}, "analysis": "解析失败"}
    
    def _try_parse_json_format(self, response: str) -> Optional[Dict]:
        """尝试从响应中提取JSON内容"""
        try:
            json_patterns = [
                r'```json\s*(.*?)\s*```',
                r'```\s*({\s*".*?}\s*)\s*```',
                r'({[\s\S]*"add_files"[\s\S]*})',
            ]
            
            for pattern in json_patterns:
                json_match = re.search(pattern, response, re.DOTALL | re.IGNORECASE)
                if json_match:
                    json_str = json_match.group(1)
                    try:
                        data = json.loads(json_str)
                        
                        result = {
                            "add": data.get("add_files", {}),
                            "modify": data.get("modify_files", {}),
                            "analysis": data.get("analysis", "")
                        }
                        
                        if self._validate_parsed_result(result):
                            return result
                            
                    except json.JSONDecodeError as e:
                        print(f"JSON解析错误: {e}")
                        continue
            
            return None
            
        except Exception as e:
            print(f"JSON格式解析失败: {e}")
            return None
    
    def _try_parse_traditional_format(self, response: str) -> Optional[Dict]:
        """尝试解析传统的文本格式"""
        try:
            add_files = {}
            modify_files = {}
            
            lines = response.split('\n')
            current_section = None
            current_file = None
            current_content = []
            
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                
                section_keywords = {
                    'add': ['需要增添的文件', '增添文件', 'add_files', 'add files', '新增文件'],
                    'modify': ['修改完毕的文件', '修改文件', 'modify_files', 'modify files', '修改的文件']
                }
                
                for section_type, keywords in section_keywords.items():
                    if any(keyword in line_stripped.lower() for keyword in keywords):
                        if current_file and current_content:
                            content = '\n'.join(current_content).strip()
                            if current_section == 'add':
                                add_files[current_file] = content
                            elif current_section == 'modify':
                                modify_files[current_file] = content
                        
                        current_section = section_type
                        current_file = None
                        current_content = []
                        break
                
                if current_section and line_stripped:
                    if self._is_valid_java_file_path(line_stripped):
                        if current_file and current_content:
                            content = '\n'.join(current_content).strip()
                            if current_section == 'add':
                                add_files[current_file] = content
                            elif current_section == 'modify':
                                modify_files[current_file] = content
                        
                        current_file = line_stripped
                        current_content = []
                    elif current_file:
                        current_content.append(line)
            
            if current_file and current_content:
                content = '\n'.join(current_content).strip()
                if current_section == 'add':
                    add_files[current_file] = content
                elif current_section == 'modify':
                    modify_files[current_file] = content
            
            result = {"add": add_files, "modify": modify_files}
            
            if self._validate_parsed_result(result):
                return result
            
            return None
            
        except Exception as e:
            print(f"传统文本格式解析失败: {e}")
            return None
    
    def _try_parse_by_patterns(self, response: str) -> Optional[Dict]:
        """通过模式匹配尝试提取内容"""
        try:
            java_file_pattern = r'src/main/java/[\w/]+\.java'
            file_paths = re.findall(java_file_pattern, response)
            
            if not file_paths:
                return None
            
            modify_files = {}
            add_files = {}
            
            for file_path in file_paths:
                pattern = f"{re.escape(file_path)}[\\s\\S]*?```[\\s\\S]*?(package[\\s\\S]*?)```"
                match = re.search(pattern, response, re.IGNORECASE)
                
                if match:
                    code_content = match.group(1).strip()
                    if self._looks_like_java_code(code_content):
                        if "class" in code_content:
                            modify_files[file_path] = code_content
            
            result = {"add": add_files, "modify": modify_files}
            
            if self._validate_parsed_result(result):
                return result
            
            return None
            
        except Exception as e:
            print(f"模式匹配解析失败: {e}")
            return None
    
    def _validate_parsed_result(self, result: Dict) -> bool:
        """验证解析结果的有效性"""
        add_files = result.get("add", {})
        modify_files = result.get("modify", {})
        
        if not add_files and not modify_files:
            return False
        
        all_files = {**add_files, **modify_files}
        
        for file_path, content in all_files.items():
            if not content or not content.strip():
                continue
                
            if not self._looks_like_java_code(content):
                print(f" 文件 {file_path} 的内容不像有效的Java代码")
                return False
        
        return True
    
    def _is_valid_java_file_path(self, text: str) -> bool:
        """判断文本是否是有效的Java文件路径"""
        text = text.strip().strip('`').strip('"').strip("'")
        
        indicators = [
            'src/main/java' in text,
            text.endswith('.java'),
            '/' in text,
            not text.startswith('package'),
            not text.startswith('import'),
            not text.startswith('public'),
            not text.startswith('private'),
            not text.startswith('//'),
            not text.startswith('/*')
        ]
        
        return sum(indicators) >= 2
    
    def _looks_like_java_code(self, content: str) -> bool:
        """判断内容是否看起来像Java代码"""
        if not content or len(content.strip()) < 10:
            return False
        
        java_keywords = ['package', 'import', 'class', 'interface', 'public', 'private', 'protected']
        java_patterns = [r'\bclass\s+\w+', r'\bpublic\s+', r'\bprivate\s+', r'package\s+[\w.]+;']
        
        keyword_count = sum(1 for keyword in java_keywords if keyword in content)
        pattern_count = sum(1 for pattern in java_patterns if re.search(pattern, content))
        
        return keyword_count >= 2 or pattern_count >= 1


class MavenCompiler:
    """Maven编译执行类（保持原有功能不变）"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.maven_command = self._get_maven_command()
    
    def _get_maven_command(self) -> str:
        """根据操作系统返回正确的Maven命令"""
        if platform.system().lower() == 'windows':
            possible_commands = ['mvn.cmd', 'mvn.bat', 'mvn']
            
            for cmd in possible_commands:
                try:
                    result = subprocess.run(
                        [cmd, '--version'], 
                        capture_output=True, 
                        text=True, 
                        timeout=10,
                        shell=True
                    )
                    if result.returncode == 0:
                        print(f"✓ 检测到Maven命令: {cmd}")
                        return cmd
                except (subprocess.TimeoutExpired, FileNotFoundError):
                    continue
            
            print("使用默认Maven命令: mvn.cmd")
            return 'mvn.cmd'
        else:
            return 'mvn'
    
    def clean_and_compile(self) -> Tuple[bool, str]:
        """执行Maven清理和编译"""
        try:
            original_dir = os.getcwd()
            os.chdir(self.project_path)
            print(f" 已切换到项目目录: {self.project_path}")
            
            print(f" 正在清理项目...")
            clean_result = subprocess.run(
                [self.maven_command, 'clean'], 
                capture_output=True, 
                text=True, 
                timeout=300,
                shell=True
            )
            
            if clean_result.returncode != 0:
                print(f" 清理过程出现警告，继续执行编译...")
            else:
                print(" 项目清理完成")
            
            print(f" 正在编译项目...")
            compile_result = subprocess.run(
                [self.maven_command, 'package'], 
                capture_output=True, 
                text=True, 
                timeout=600,
                shell=True
            )
            
            os.chdir(original_dir)
            
            success = compile_result.returncode == 0
            
            output_parts = []
            if clean_result.stdout:
                output_parts.append("=== 清理输出 ===")
                output_parts.append(clean_result.stdout)
            if clean_result.stderr:
                output_parts.append("=== 清理错误 ===")
                output_parts.append(clean_result.stderr)
            if compile_result.stdout:
                output_parts.append("=== 编译输出 ===")
                output_parts.append(compile_result.stdout)
            if compile_result.stderr:
                output_parts.append("=== 编译错误 ===")
                output_parts.append(compile_result.stderr)
            
            full_output = "\n".join(output_parts)
            
            if success:
                print(" 编译成功！")
            else:
                print(" 编译失败")
                print(f"返回码: {compile_result.returncode}")
            
            return success, full_output
            
        except subprocess.TimeoutExpired as e:
            os.chdir(original_dir)
            error_msg = f"编译超时 ({e.timeout}秒): {e.cmd}"
            print(f" {error_msg}")
            return False, error_msg
            
        except FileNotFoundError as e:
            os.chdir(original_dir)
            error_msg = f"无法找到Maven命令 '{self.maven_command}': {e}"
            print(f" {error_msg}")
            return False, error_msg
            
        except Exception as e:
            os.chdir(original_dir)
            error_msg = f"编译过程发生未知错误: {e}"
            print(f" {error_msg}")
            return False, error_msg
    
    def test_maven_connection(self) -> bool:
        """测试Maven命令是否可用"""
        try:
            print(f" 测试Maven命令: {self.maven_command}")
            result = subprocess.run(
                [self.maven_command, '--version'], 
                capture_output=True, 
                text=True, 
                timeout=30,
                shell=True
            )
            
            if result.returncode == 0:
                print(" Maven命令测试成功")
                return True
            else:
                print(f" Maven命令测试失败，返回码: {result.returncode}")
                return False
                
        except Exception as e:
            print(f" Maven命令测试异常: {e}")
            return False


class FileManager:
    """文件管理类（保持原有功能不变）"""
    
    def __init__(self, project_root: str):
        self.project_root = Path(project_root)
    
    def read_file(self, relative_path: str) -> Optional[str]:
        """读取文件内容"""
        try:
            file_path = self.project_root / relative_path
            if file_path.exists():
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                print(f" 成功读取文件: {relative_path} ({len(content)} 字符)")
                return content
            else:
                print(f" 文件不存在: {relative_path}")
                return None
        except Exception as e:
            print(f"✗ 读取文件失败 {relative_path}: {e}")
            return None
    
    def write_file(self, relative_path: str, content: str) -> bool:
        """写入文件内容"""
        try:
            file_path = self.project_root / relative_path
            
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            print(f" 已写入文件: {relative_path} ({len(content)} 字符)")
            return True
            
        except Exception as e:
            print(f" 写入文件失败 {relative_path}: {e}")
            return False
    
    def read_multiple_files(self, file_paths: List[str]) -> Dict[str, str]:
        """批量读取多个文件的内容"""
        file_contents = {}
        
        print(f" 开始读取 {len(file_paths)} 个文件...")
        
        for i, path in enumerate(file_paths, 1):
            print(f"  [{i}/{len(file_paths)}] 读取: {path}")
            content = self.read_file(path)
            if content is not None:
                file_contents[path] = content
            else:
                print(f"     跳过文件: {path}")
        
        success_count = len(file_contents)
        print(f" 读取结果: {success_count}/{len(file_paths)} 个文件成功")
        
        return file_contents


class EnhancedAutoCodeFixer:
    """
    增强版自动代码修复主控制类 v3.0 - 支持运行时错误修复
    
    这个版本在原有编译错误修复基础上，新增了完整的运行时错误处理流程。
    现在系统可以：
    1. 修复编译错误直到编译成功
    2. 自动运行程序进行功能测试
    3. 捕获和分析运行时异常
    4. 修复运行时错误并重新验证
    5. 确保最终程序能够正常运行
    """
    
    def __init__(self, api_key: str, base_path: str, debug_mode: bool = True):
        self.deepseek = EnhancedDeepSeekClient(api_key, debug_mode=debug_mode)
        self.base_path = Path(base_path)
        self.max_attempts = 10  # 编译和运行时修复的最大尝试次数
        self.debug_mode = debug_mode
        
        self.project_structures = {
            "ENRE-python": """
ENRE-python/
├── pom.xml（主要构建配置文件）
├── readme.md
└── src/
    └── main/
        ├── java/
        │   ├── client/
        │   │   ├── Main.java (程序入口)
        │   │   └── TemplateWork.java (模板工作类)
        │   ├── entitybuilder/
        │   │   ├── pybuilder/
        │   │   │   ├── pyentity/ (Python实体定义)
        │   │   │   ├── pyvisitor/ (Python语法树访问器)
        │   │   │   └── PyConstantString.java
        │   │   └── BuilderIntf.java (构建器接口)
        │   ├── formator/ (格式化输出)
        │   ├── hianalyzer/ (高级分析器)
        │   ├── parser/ (Python语法解析器)
        │   ├── priextractor/ (主要提取器)
        │   ├── uerr/ (通用实体和错误定义)
        │   ├── util/ (工具类)
        │   └── writer/ (输出写入器)
        └── resources/
            └── META-INF/
                └── MANIFEST.MF
            """,
            
            "ENRE-go": """
ENRE-go/
├── pom.xml（主要构建配置文件）
├── readme.md
└── src/
    └── main/
        ├── java/
        │   ├── client/
        │   │   ├── Main.java (程序入口)
        │   │   └── TemplateWork.java (模板工作类)
        │   ├── entitybuilder/
        │   │   ├── gobuilder/
        │   │   │   ├── goentity/ (Go实体定义)
        │   │   │   ├── govisitor/ (Go语法树访问器)
        │   │   │   └── GoConstantString.java
        │   │   └── BuilderIntf.java (构建器接口)
        │   ├── formator/ (格式化输出)
        │   ├── hianalyzer/ (高级分析器)
        │   ├── parser/ (Go语法解析器)
        │   ├── priextractor/ (主要提取器)
        │   ├── uerr/ (通用实体和错误定义)
        │   ├── util/ (工具类)
        │   └── writer/ (输出写入器)
        └── resources/
            └── META-INF/
                └── MANIFEST.MF
            """
        }
    
    def fix_project_with_runtime_testing(self, project_name: str) -> bool:
        """
        完整的项目修复流程 - 包含编译和运行时测试
        
        这是新的核心方法，它不仅确保代码能编译成功，
        还要验证程序能够正常运行，这才是真正的"修复完成"。
        """
        project_path = self.base_path / "generated_repositories" / project_name
        
        if not project_path.exists():
            print(f" 错误: 项目路径不存在 - {project_path}")
            return False
        
        print(f"\n{'='*80}")
        print(f" 开始完整修复项目: {project_name}")
        print(f" 项目路径: {project_path}")
        print(f" 目标: 编译成功 + 运行成功")
        if self.debug_mode:
            print(f" 调试模式: 已启用")
            print(f" 日志目录: {project_path.parent}/debug_logs/")
        print(f"{'='*80}")
        
        # 第一阶段：编译修复
        print(f"\n 第一阶段: 编译错误修复")
        print("="*50)
        
        compile_success = self._fix_compile_errors(project_path, project_name)
        
        if not compile_success:
            print(f"\n 第一阶段失败: 无法修复编译错误")
            return False
        
        print(f"\n 第一阶段完成: 编译错误已修复")
        
        # 第二阶段：运行时测试和修复
        print(f"\n 第二阶段: 运行时测试和修复")
        print("="*50)
        
        runtime_success = self._test_and_fix_runtime_errors(project_path, project_name)
        
        if runtime_success:
            print(f"\n 项目 {project_name} 完整修复成功！")
            print(f" 编译成功  运行成功")
            return True
        else:
            print(f"\n 项目 {project_name} 运行时修复失败")
            print(f" 编译成功  运行失败")
            return False
    
    def _fix_compile_errors(self, project_path: Path, project_name: str) -> bool:
        """
        修复编译错误（原有逻辑）
        
        这个方法保持原有的编译错误修复逻辑不变，
        确保项目能够成功编译和打包。
        """
        compiler = MavenCompiler(project_path)
        file_manager = FileManager(project_path)
        
        print("\n 编译环境检查...")
        if not compiler.test_maven_connection():
            print(" Maven环境检查失败")
            return False
        
        for attempt in range(1, self.max_attempts + 1):
            print(f"\n 编译修复第 {attempt} 次尝试")
            print("-" * 40)
            
            print(" 执行Maven编译...")
            success, compile_output = compiler.clean_and_compile()
            
            if success:
                print(f" 编译修复成功！(共 {attempt} 次尝试)")
                return True
            
            print(f" 编译输出长度: {len(compile_output)} 字符")
            
            print("\n AI编译错误分析...")
            file_analysis = self.deepseek.analyze_error(
                compile_output, 
                self.project_structures[project_name]
            )
            
            modify_files = file_analysis.get("modify", [])
            add_files = file_analysis.get("add", [])
            
            print(f" 分析结果:")
            print(f"  - 需要修改的文件: {len(modify_files)} 个")
            print(f"  - 需要添加的文件: {len(add_files)} 个")
            
            if not modify_files and not add_files:
                print(" AI未能识别需要修改的文件，跳过此次尝试")
                continue
            
            print("\n 读取相关文件内容...")
            file_contents = file_manager.read_multiple_files(modify_files)
            
            if not file_contents:
                print(" 无法读取任何相关文件，跳过此次尝试")
                continue
            
            print("\n AI生成编译修复方案...")
            fix_solution = self.deepseek.fix_code(compile_output, file_contents)
            
            add_solutions = fix_solution.get("add", {})
            modify_solutions = fix_solution.get("modify", {})
            
            if not add_solutions and not modify_solutions:
                print(" AI未能生成有效的修复方案")
                continue
            
            print("\n 应用编译修复方案...")
            applied_count = self._apply_fix_solutions(
                file_manager, add_solutions, modify_solutions
            )
            
            if applied_count > 0:
                print(f" 成功应用了 {applied_count} 个文件的修复")
                time.sleep(2)
            else:
                print(" 没有成功应用任何修复")
                continue
        
        print(f"\n 编译修复失败: {self.max_attempts} 次尝试后仍有编译错误")
        return False
    
    def _test_and_fix_runtime_errors(self, project_path: Path, project_name: str) -> bool:
        """
        测试和修复运行时错误
        
        这是全新的功能模块，专门处理程序运行时出现的各种异常。
        它会反复测试程序运行，直到程序能够正常执行。
        """
        runner = ProgramRunner(project_path, project_name, self.debug_mode)
        file_manager = FileManager(project_path)
        compiler = MavenCompiler(project_path)
        
        for attempt in range(1, self.max_attempts + 1):
            print(f"\n 运行时测试第 {attempt} 次尝试")
            print("-" * 40)
            
            # 步骤1：运行程序测试
            print(" 执行程序运行测试...")
            success, runtime_output, error_type = runner.test_program_execution()
            
            if success:
                print(f" 运行时测试成功！(共 {attempt} 次尝试)")
                return True
            
            print(f" 运行输出长度: {len(runtime_output)} 字符")
            print(f" 错误类型: {error_type}")
            
            # 步骤2：AI分析运行时错误
            print("\n AI运行时错误分析...")
            runtime_analysis = self.deepseek.analyze_runtime_error(
                runtime_output, 
                error_type,
                self.project_structures[project_name],
                project_name
            )
            
            modify_files = runtime_analysis.get("modify", [])
            add_files = runtime_analysis.get("add", [])
            
            print(f" 运行时分析结果:")
            print(f"  - 需要修改的文件: {len(modify_files)} 个")
            print(f"  - 需要添加的文件: {len(add_files)} 个")
            
            if not modify_files and not add_files:
                print(" AI未能识别需要修改的文件")
                self._provide_runtime_debugging_guidance(attempt, error_type, runtime_output)
                continue
            
            # 步骤3：读取相关文件
            print("\n 读取运行时相关文件...")
            file_contents = file_manager.read_multiple_files(modify_files)
            
            if not file_contents:
                print(" 无法读取任何相关文件")
                continue
            
            # 步骤4：AI生成运行时修复方案
            print("\n AI生成运行时修复方案...")
            runtime_fix = self.deepseek.fix_runtime_error(
                runtime_output, 
                error_type, 
                file_contents, 
                project_name
            )
            
            add_solutions = runtime_fix.get("add", {})
            modify_solutions = runtime_fix.get("modify", {})
            analysis = runtime_fix.get("analysis", "")
            
            print(f" AI运行时分析: {analysis}" if analysis else " AI运行时分析: 无具体分析")
            
            if not add_solutions and not modify_solutions:
                print(" AI未能生成有效的运行时修复方案")
                continue
            
            # 步骤5：应用运行时修复
            print("\n 应用运行时修复方案...")
            applied_count = self._apply_fix_solutions(
                file_manager, add_solutions, modify_solutions
            )
            
            if applied_count == 0:
                print(" 没有成功应用任何运行时修复")
                continue
            
            print(f" 成功应用了 {applied_count} 个文件的运行时修复")
            
            # 步骤6：重新编译验证
            print("\n 重新编译验证修复效果...")
            compile_success, compile_output = compiler.clean_and_compile()
            
            if not compile_success:
                print(" 运行时修复导致编译失败，需要重新修复编译错误")
                
                # 如果运行时修复导致编译错误，尝试快速修复
                quick_fix_success = self._quick_fix_compile_after_runtime_fix(
                    compile_output, file_manager, project_name
                )
                
                if not quick_fix_success:
                    print(" 无法快速修复编译错误，建议重新开始完整流程")
                    return False
                
                # 再次验证编译
                compile_success, _ = compiler.clean_and_compile()
                if not compile_success:
                    print(" 快速编译修复失败")
                    continue
            
            print(" 重新编译成功，继续运行时测试...")
            time.sleep(2)
        
        print(f"\n 运行时修复失败: {self.max_attempts} 次尝试后仍有运行时错误")
        return False
    
    def _quick_fix_compile_after_runtime_fix(self, compile_output: str, 
                                           file_manager: FileManager, 
                                           project_name: str) -> bool:
        """
        运行时修复后的快速编译修复
        
        当运行时修复导致新的编译错误时，这个方法会尝试快速修复，
        避免重新开始整个流程。
        """
        print(" 尝试快速修复运行时修复引起的编译错误...")
        
        try:
            # 快速分析编译错误
            file_analysis = self.deepseek.analyze_error(
                compile_output, 
                self.project_structures[project_name]
            )
            
            modify_files = file_analysis.get("modify", [])
            
            if not modify_files:
                return False
            
            # 只读取需要修改的文件
            file_contents = file_manager.read_multiple_files(modify_files)
            
            if not file_contents:
                return False
            
            # 生成快速修复方案
            fix_solution = self.deepseek.fix_code(compile_output, file_contents)
            
            add_solutions = fix_solution.get("add", {})
            modify_solutions = fix_solution.get("modify", {})
            
            if not add_solutions and not modify_solutions:
                return False
            
            # 应用快速修复
            applied_count = self._apply_fix_solutions(
                file_manager, add_solutions, modify_solutions
            )
            
            return applied_count > 0
            
        except Exception as e:
            print(f" 快速修复过程出错: {e}")
            return False
    
    def _provide_runtime_debugging_guidance(self, attempt: int, error_type: str, runtime_output: str):
        """
        提供运行时错误调试指导
        
        当运行时修复失败时，提供针对性的调试建议。
        """
        print(f"\n 第 {attempt} 次运行时尝试的调试建议:")
        print(f" 错误类型: {error_type}")
        
        type_specific_guidance = {
            "NULL_POINTER": [
                "检查对象初始化是否完整",
                "查看方法调用链中哪里可能返回null",
                "添加null检查和防御性编程代码",
                "检查静态变量和单例模式的初始化"
            ],
            "FILE_NOT_FOUND": [
                "检查文件路径是否正确（相对路径vs绝对路径）",
                "确认所需文件是否存在于预期位置",
                "检查文件权限和访问权限",
                "查看资源文件是否正确打包到JAR中"
            ],
            "CLASS_NOT_FOUND": [
                "检查类路径配置是否正确",
                "确认依赖的JAR包是否包含所需类",
                "验证包名和类名是否正确",
                "检查动态类加载代码"
            ],
            "TIMEOUT": [
                "检查是否存在死循环",
                "查看是否有等待用户输入的代码",
                "检查网络或文件IO操作是否阻塞",
                "查看线程同步和资源竞争问题"
            ]
        }
        
        guidance = type_specific_guidance.get(error_type, [
            "仔细分析异常堆栈跟踪",
            "检查程序逻辑和数据流",
            "查看输入参数是否有效",
            "添加更多的错误处理代码"
        ])
        
        for i, tip in enumerate(guidance, 1):
            print(f"  {i}. {tip}")
        
        print("\n 调试资源:")
        print("  - 查看 debug_logs/runtime_*.txt 文件了解详细运行信息")
        print("  - 检查 debug_logs/runtime_fix_*.txt 文件了解AI修复尝试")
        print("  - 分析程序的异常堆栈跟踪找出问题根源")
    
    def _apply_fix_solutions(self, file_manager: FileManager, 
                           add_solutions: Dict[str, str], 
                           modify_solutions: Dict[str, str]) -> int:
        """应用修复方案（复用原有逻辑）"""
        applied_count = 0
        
        if add_solutions:
            print("   添加新文件:")
            for file_path, content in add_solutions.items():
                if content and content.strip():
                    if file_manager.write_file(file_path, content):
                        applied_count += 1
                        print(f"    ✓ 已添加: {file_path}")
                    else:
                        print(f"    ✗ 添加失败: {file_path}")
                else:
                    print(f"    ⚠ 跳过空内容文件: {file_path}")
        
        if modify_solutions:
            print("   修改现有文件:")
            for file_path, content in modify_solutions.items():
                if content and content.strip():
                    if file_manager.write_file(file_path, content):
                        applied_count += 1
                        print(f"    ✓ 已修改: {file_path}")
                    else:
                        print(f"    ✗ 修改失败: {file_path}")
                else:
                    print(f"    ⚠ 跳过空内容文件: {file_path}")
        
        return applied_count
    
    # 保持原有的方法，支持向后兼容
    def fix_python_only(self) -> bool:
        """只修复ENRE-python项目（现在包含运行时测试）"""
        return self.fix_project_with_runtime_testing("ENRE-python")
    
    def fix_go_only(self) -> bool:
        """只修复ENRE-go项目（现在包含运行时测试）"""
        return self.fix_project_with_runtime_testing("ENRE-go")
    
    def fix_runtime_only(self, project_name: str) -> bool:
        """
        直接从运行时开始修复
        
        这个方法专门处理已知编译正常，但运行时有问题的情况。
        就像专科医生直接治疗特定症状，不需要全面体检。
        
        适用场景：
        1. 代码已经能够编译成功
        2. 只需要解决运行时异常
        3. 快速迭代和测试运行时修复
        """
        project_path = self.base_path / "generated_repositories" / project_name
        
        if not project_path.exists():
            print(f" 错误: 项目路径不存在 - {project_path}")
            return False
        
        print(f"\n{'='*80}")
        print(f" 直接运行时修复模式: {project_name}")
        print(f" 项目路径: {project_path}")
        print(f" 模式: 跳过编译检查，直接运行时测试和修复")
        print(f" 假设: 代码已能编译成功，专注解决运行时问题")
        if self.debug_mode:
            print(f" 调试模式: 已启用")
            print(f" 日志目录: {project_path.parent}/debug_logs/")
        print(f"{'='*80}")
        
        # 首先验证项目是否已经编译成功
        print("\n 验证项目编译状态...")
        runner = ProgramRunner(project_path, project_name, self.debug_mode)
        
        # 检查JAR文件是否存在
        config = runner.run_configs.get(project_name)
        if not config:
            print(f" 不支持的项目类型: {project_name}")
            return False
        
        jar_path = project_path / config["jar_file"].replace("./", "")
        if not jar_path.exists():
            print(f" JAR文件不存在: {jar_path}")
            print(" 建议: 请先进行编译修复，或使用完整修复模式")
            return False
        
        print(f" JAR文件已存在: {jar_path}")
        print(f" 文件大小: {jar_path.stat().st_size} 字节")
        
        # 直接进入运行时测试和修复循环
        print(f"\n 开始运行时专项修复...")
        runtime_success = self._test_and_fix_runtime_errors(project_path, project_name)
        
        if runtime_success:
            print(f"\n 项目 {project_name} 运行时修复成功！")
            print(f" 程序现在可以正常运行")
            return True
        else:
            print(f"\n 项目 {project_name} 运行时修复失败")
            print(f" 建议: 可能需要使用完整修复模式解决更深层的问题")
            return False
    
    def fix_both_projects(self) -> Tuple[bool, bool]:
        """依次修复两个项目（现在包含运行时测试）"""
        print(" 开始批量修复（包含运行时测试）...")
        python_success = self.fix_project_with_runtime_testing("ENRE-python")
        go_success = self.fix_project_with_runtime_testing("ENRE-go")
        return python_success, go_success
    
    def fix_both_projects_runtime_only(self) -> Tuple[bool, bool]:
        """
        批量运行时专项修复
        
        为两个项目都执行直接运行时修复，
        适合已知两个项目都能编译，只需要解决运行时问题的场景。
        """
        print(" 开始批量运行时专项修复...")
        python_success = self.fix_runtime_only("ENRE-python")
        go_success = self.fix_runtime_only("ENRE-go")
        return python_success, go_success
    
    # 为向后兼容保留原有的编译修复方法
    def fix_project(self, project_name: str) -> bool:
        """仅编译修复（保持向后兼容）"""
        project_path = self.base_path / "generated_repositories" / project_name
        
        if not project_path.exists():
            print(f" 错误: 项目路径不存在 - {project_path}")
            return False
        
        print(f"\n{'='*70}")
        print(f" 开始修复项目: {project_name} (仅编译修复)")
        print(f" 项目路径: {project_path}")
        print(f"{'='*70}")
        
        return self._fix_compile_errors(project_path, project_name)


def test_system_functionality(api_key: str):
    """
    测试系统功能 - 现在包含运行时功能测试
    
    这个测试函数不仅验证编译修复功能，还会测试新增的运行时修复能力。
    """
    print(" 开始系统功能测试（包含运行时功能）...")
    
    print("\n 测试AI客户端连接...")
    try:
        test_client = EnhancedDeepSeekClient(api_key, debug_mode=True)
        
        # 测试编译错误分析
        print("\n 测试编译错误智能依赖分析...")
        test_compile_error = """
[ERROR] /project/src/main/java/uerr/RelationInterfaceImpl.java:[7,8] uerr.RelationInterfaceImpl不是抽象的, 并且未覆盖uerr.RelationInterface中的抽象方法getImplementDepsLocation(java.lang.String)
"""
        
        dependencies = test_client._extract_interface_dependencies(test_compile_error)
        if dependencies:
            print(f" 编译错误依赖分析测试成功，识别出 {len(dependencies)} 个依赖文件")
        else:
            print(" 编译错误依赖分析未识别出依赖文件")
        
        # 测试运行时错误分析
        print("\n 测试运行时错误分析...")
        test_runtime_error = """
Exception in thread "main" java.lang.NullPointerException
        at util.FileUtil.RecursiveFindFile(FileUtil.java:22)
        at util.FileUtil.<init>(FileUtil.java:11)
        at entitybuilder.BuilderIntf.run(BuilderIntf.java:35)
"""
        
        runtime_analysis = test_client.analyze_runtime_error(
            test_runtime_error, 
            "NULL_POINTER",
            "测试项目结构",
            "ENRE-python"
        )
        
        if runtime_analysis.get("modify") or runtime_analysis.get("add"):
            print(" 运行时错误分析测试成功")
        else:
            print(" 运行时错误分析测试未返回有效结果")
        
        # 测试程序运行器
        print("\n 测试程序运行器功能...")
        # 这里只测试配置，不实际运行
        from pathlib import Path
        test_path = Path(".")
        runner = ProgramRunner(test_path, "ENRE-python", debug_mode=True)
        
        if "ENRE-python" in runner.run_configs:
            print(" 程序运行器配置测试成功")
        else:
            print(" 程序运行器配置可能有问题")
        
        print("\n 系统功能测试完成")
        return True
        
    except Exception as e:
        print(f" 系统功能测试失败: {e}")
        return False


def main():
    """
    主程序入口 v3.1 - 支持完整的编译+运行时修复，以及直接运行时修复
    
    这个版本提供了三种不同层次的修复策略：
    1. 完整修复：编译 + 运行时 （最全面）
    2. 运行时专项修复：直接解决运行时问题（最高效）  
    3. 仅编译修复：传统模式（最基础）
    """
    print("="*90)
    print(" 增强版自动代码修复系统 v3.1")
    print("基于DeepSeek大模型的智能Java项目修复工具")
    print("版本: 3.1 Enhanced Edition with Direct Runtime Fixing")
    print("="*90)
    
    print("\n 系统特性:")
    print("  ✓ 多层次AI响应解析策略")
    print("  ✓ 详细的调试日志记录")
    print("  ✓ 鲁棒性错误处理")
    print("  ✓ 渐进式修复流程")
    print("  ✓ 智能文件管理")
    print("  ✓ 智能依赖分析")
    print("  ✓ 自动接口文件发现")
    print("  ✓ 程序运行时测试")
    print("  ✓ 运行时错误智能修复")
    print("  ✓ 完整的编译+运行验证循环")
    print("   直接运行时专项修复 (NEW!)")
    print("   跳过编译检查的快速修复模式 (NEW!)")
    
    # 获取配置
    print("\n🔧 系统配置")
    api_key = input("请输入DeepSeek API密钥: ").strip()
    if not api_key:
        print(" API密钥不能为空")
        return
    
    base_path = input("请输入包含generated_repositories文件夹的路径 (默认为当前目录): ").strip()
    if not base_path:
        base_path = "."
    
    # 验证路径
    repos_path = Path(base_path) / "generated_repositories"
    if not repos_path.exists():
        print(f" 路径不存在: {repos_path}")
        return
    
    # 询问是否进行系统测试
    test_choice = input("\n 是否先进行系统功能测试？(y/n, 默认为y): ").strip().lower()
    if test_choice != 'n':
        print("\n" + "="*50)
        if not test_system_functionality(api_key):
            print(" 系统测试未完全通过，但您可以继续使用主要功能")
            continue_choice = input("是否继续？(y/n): ").strip().lower()
            if continue_choice != 'y':
                return
        print("="*50)
    
    # 初始化修复器
    debug_mode = input("\n 是否启用调试模式？(y/n, 默认为y): ").strip().lower() != 'n'
    fixer = EnhancedAutoCodeFixer(api_key, base_path, debug_mode=debug_mode)
    
    # 主循环
    while True:
        print("\n" + "="*70)
        print(" 请选择要执行的操作:")
        print()
        print(" 完整修复模式 (编译 + 运行):")
        print("  1. 完整修复 ENRE-python 项目")
        print("  2. 完整修复 ENRE-go 项目") 
        print("  3. 完整修复两个项目")
        print()
        print(" 运行时专项修复模式 (跳过编译检查):")
        print("  4. 运行时专修 ENRE-python 项目")
        print("  5. 运行时专修 ENRE-go 项目")
        print("  6. 运行时专修两个项目")
        print()
        print(" 传统编译修复模式:")
        print("  7. 仅编译修复 ENRE-python 项目")
        print("  8. 仅编译修复 ENRE-go 项目")
        print()
        print(" 系统工具:")
        print("  9. 重新进行系统测试")
        print("  0. 退出程序")
        print("="*70)
        
        choice = input("请输入选项 (0-9): ").strip()
        
        if choice == "1":
            print(f"\n 开始完整修复 ENRE-python 项目（编译+运行）...")
            success = fixer.fix_python_only()
            if success:
                print("\n ENRE-python 项目完整修复成功！")
            else:
                print("\n ENRE-python 项目完整修复失败")
                
        elif choice == "2":
            print(f"\n 开始完整修复 ENRE-go 项目（编译+运行）...")
            success = fixer.fix_go_only()
            if success:
                print("\n ENRE-go 项目完整修复成功！")
            else:
                print("\n ENRE-go 项目完整修复失败")
                
        elif choice == "3":
            print(f"\n 开始批量完整修复项目（编译+运行）...")
            python_success, go_success = fixer.fix_both_projects()
            print(f"\n 最终修复结果:")
            print(f"  ENRE-python: {' 完全成功' if python_success else ' 失败'}")
            print(f"  ENRE-go: {' 完全成功' if go_success else ' 失败'}")
            
        elif choice == "4":
            print(f"\n 开始运行时专修 ENRE-python 项目...")
            success = fixer.fix_runtime_only("ENRE-python")
            if success:
                print("\n ENRE-python 项目运行时修复成功！")
            else:
                print("\n ENRE-python 项目运行时修复失败")
                print(" 建议: 如果问题复杂，请尝试完整修复模式")
                
        elif choice == "5":
            print(f"\n 开始运行时专修 ENRE-go 项目...")
            success = fixer.fix_runtime_only("ENRE-go")
            if success:
                print("\n ENRE-go 项目运行时修复成功！")
            else:
                print("\n ENRE-go 项目运行时修复失败")
                print(" 建议: 如果问题复杂，请尝试完整修复模式")
                
        elif choice == "6":
            print(f"\n 开始批量运行时专修...")
            python_success, go_success = fixer.fix_both_projects_runtime_only()
            print(f"\n 运行时修复结果:")
            print(f"  ENRE-python: {' 成功' if python_success else ' 失败'}")
            print(f"  ENRE-go: {' 成功' if go_success else ' 失败'}")
            
        elif choice == "7":
            print(f"\n 开始仅编译修复 ENRE-python 项目...")
            success = fixer.fix_project("ENRE-python")
            if success:
                print("\n ENRE-python 项目编译修复成功！")
                print(" 提示: 建议继续进行运行时测试以确保程序正常工作")
            else:
                print("\n ENRE-python 项目编译修复失败")
                
        elif choice == "8":
            print(f"\n 开始仅编译修复 ENRE-go 项目...")
            success = fixer.fix_project("ENRE-go")
            if success:
                print("\n ENRE-go 项目编译修复成功！")
                print(" 提示: 建议继续进行运行时测试以确保程序正常工作")
            else:
                print("\n ENRE-go 项目编译修复失败")
                
        elif choice == "9":
            print(f"\n 重新进行系统测试...")
            test_system_functionality(api_key)
            
        elif choice == "0":
            print("\n 感谢使用增强版自动代码修复系统 v3.1！")
            print(" 如果遇到问题，请查看debug_logs目录中的详细日志")
            print(" 新版本现在支持三种修复模式:")
            print("    完整修复: 编译 + 运行时全覆盖")
            print("    运行时专修: 快速解决运行时问题")  
            print("    编译修复: 传统编译问题解决")
            print(" 选择最适合您需求的修复策略!")
            break
            
        else:
            print(" 无效选项，请重新选择")


if __name__ == "__main__":
    main()