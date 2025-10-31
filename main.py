import asyncio
import os
import astrbot.api.star as star
from astrbot.api.event import filter
from astrbot.api.event import AstrMessageEvent
from astrbot.core.message.components import File
from astrbot.core.utils.astrbot_path import get_astrbot_data_path
from astrbot.core.utils.io import download_file
from astrbot.api import logger


class Main(star.Star):
    """提示词管理插件，支持添加和切换人格"""

    def __init__(self, context: star.Context) -> None:
        self.context = context
        # 跟踪等待文件的用户: {user_id: {"persona_name": str, "session_id": str, "timestamp": float, "event": AstrMessageEvent}}
        self.user_waiting_file: dict[str, dict] = {}
        # 跟踪等待切换确认的用户: {user_id: {"persona_name": str, "session_id": str, "timestamp": float, "event": AstrMessageEvent}}
        self.user_waiting_switch: dict[str, dict] = {}

    @filter.command_group("prompt")
    def prompt(self):
        """提示词管理命令组"""
        pass

    @prompt.command("")
    async def prompt_help(self, event: AstrMessageEvent):
        """显示插件帮助"""
        help_msg = """[Prompt 插件帮助]

基础命令:
- /prompt list - 列出所有人格

管理员命令:
- /prompt switch <人设名称> - 切换人格
- /prompt add <人设名称> - 添加人格(需要发送 .md 格式文档)
"""
        yield event.plain_result(help_msg)

    @prompt.command("help")
    async def prompt_help_alias(self, event: AstrMessageEvent):
        """显示插件帮助"""
        async for result in self.prompt_help(event):
            yield result

    @prompt.command("-h")
    async def prompt_help_alias2(self, event: AstrMessageEvent):
        """显示插件帮助"""
        async for result in self.prompt_help(event):
            yield result

    @prompt.command("list")
    async def prompt_list(self, event: AstrMessageEvent):
        """列出所有人格"""
        msg = "人格列表:\n"
        for persona in self.context.provider_manager.personas:
            msg += f"- {persona['name']}\n"
        if not self.context.provider_manager.personas:
            msg = "当前没有人格。"
        yield event.plain_result(msg)

    @filter.permission_type(filter.PermissionType.ADMIN)
    @prompt.command("switch")
    async def prompt_switch(self, event: AstrMessageEvent, persona_name: str = ""):
        """切换人格（需要管理员权限）"""
        if not persona_name:
            yield event.plain_result("使用方法: /prompt switch <人设名称>")
            return

        umo = event.unified_msg_origin
        cid = await self.context.conversation_manager.get_curr_conversation_id(umo)

        if not cid:
            yield event.plain_result(
                "当前没有对话，请先开始对话或使用 /new 创建一个对话。"
            )
            return

        # 检查人格是否存在
        persona = next(
            (
                p
                for p in self.context.provider_manager.personas
                if p["name"] == persona_name
            ),
            None,
        )

        if not persona:
            yield event.plain_result(
                f"不存在该人格: {persona_name}。使用 /prompt list 查看所有。"
            )
            return

        # 切换人格
        await self.context.conversation_manager.update_conversation_persona_id(
            umo, persona_name
        )
        yield event.plain_result(
            f"切换人格成功: {persona_name}。如果您正在切换到不同的人格，请注意使用 /reset 来清空上下文，防止原人格对话影响现人格。"
        )

    @filter.permission_type(filter.PermissionType.ADMIN)
    @prompt.command("add")
    async def prompt_add(self, event: AstrMessageEvent, persona_name: str = ""):
        """添加人格（需要管理员权限）"""
        if not persona_name:
            yield event.plain_result("使用方法: /prompt add <人设名称>")
            return

        # 检查人格是否已存在
        existing_persona = next(
            (
                p
                for p in self.context.provider_manager.personas
                if p["name"] == persona_name
            ),
            None,
        )
        if existing_persona:
            yield event.plain_result(f"人格 {persona_name} 已存在。")
            return

        # 提示用户发送 markdown 文件
        user_id = event.get_sender_id()
        session_id = event.get_session_id()
        self.user_waiting_file[user_id] = {
            "persona_name": persona_name,
            "session_id": session_id,
            "timestamp": asyncio.get_event_loop().time(),
        }

        yield event.plain_result(
            f"请发送包含人格提示词的 .md 格式文档。\n人设名称: {persona_name}\n等待时间: 60秒"
        )

        # 在后台设置超时检查（注意：超时后只能清理状态，无法发送消息）
        asyncio.create_task(self._timeout_file_wait(user_id, 60))

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def on_message(self, event: AstrMessageEvent):
        """处理消息，用于接收文件"""
        user_id = event.get_sender_id()
        session_id = event.get_session_id()

        # 处理等待文件的用户
        if user_id in self.user_waiting_file:
            waiting_info = self.user_waiting_file[user_id]
            if waiting_info["session_id"] != session_id:
                return

            # 检查是否超时
            if asyncio.get_event_loop().time() - waiting_info.get("timestamp", 0) > 60:
                yield event.plain_result("等待文件超时，已取消添加人格操作。")
                del self.user_waiting_file[user_id]
                return

            # 检查消息中是否包含文件
            file_found = False
            for comp in event.message_obj.message:
                if isinstance(comp, File):
                    file_found = True
                    try:
                        # 获取文件路径
                        file_path = await comp.get_file()

                        # 如果是 URL，需要下载
                        if file_path.startswith("http"):
                            temp_dir = os.path.join(get_astrbot_data_path(), "temp")
                            os.makedirs(temp_dir, exist_ok=True)
                            file_name = (
                                comp.name
                                if comp.name
                                else f"{waiting_info['persona_name']}.md"
                            )
                            local_path = os.path.join(temp_dir, file_name)
                            await download_file(file_path, local_path)
                            file_path = local_path
                        elif not os.path.exists(file_path):
                            yield event.plain_result("文件不存在或无法访问。")
                            del self.user_waiting_file[user_id]
                            return

                        # 检查文件扩展名
                        if not file_path.lower().endswith(".md"):
                            yield event.plain_result(
                                "文件格式错误，请发送 .md 格式的文档。"
                            )
                            del self.user_waiting_file[user_id]
                            return

                        # 读取并解析 markdown 文件
                        with open(file_path, "r", encoding="utf-8") as f:
                            markdown_content = f.read()

                        # 解析 markdown，提取提示词
                        system_prompt = self._parse_markdown(markdown_content)

                        if not system_prompt:
                            yield event.plain_result(
                                "无法从 markdown 文件中提取提示词内容。"
                            )
                            del self.user_waiting_file[user_id]
                            return

                        # 创建人格
                        try:
                            await self.context.persona_manager.create_persona(
                                persona_id=waiting_info["persona_name"],
                                system_prompt=system_prompt,
                                begin_dialogs=None,
                                tools=None,
                            )
                            # create_persona 会自动更新 personas_v3，provider_manager.personas 会自动同步

                            yield event.plain_result(
                                f'人格 {waiting_info["persona_name"]} 添加成功！\n\n是否立即切换至此人格？回复 "是" 或 "yes" 切换，其他回复或60秒内无响应则不切换。'
                            )

                            # 等待用户确认是否切换
                            self.user_waiting_switch[user_id] = {
                                "persona_name": waiting_info["persona_name"],
                                "session_id": session_id,
                                "timestamp": asyncio.get_event_loop().time(),
                            }

                            # 在后台设置超时检查（注意：超时后只能清理状态，无法发送消息）
                            asyncio.create_task(self._timeout_switch_wait(user_id, 60))

                        except ValueError as e:
                            yield event.plain_result(f"添加人格失败: {str(e)}")
                            del self.user_waiting_file[user_id]
                            return
                        except Exception as e:
                            logger.error(f"创建人格时出错: {e}", exc_info=True)
                            yield event.plain_result(f"添加人格时发生错误: {str(e)}")
                            del self.user_waiting_file[user_id]
                            return

                        # 清理等待文件状态
                        del self.user_waiting_file[user_id]
                        return

                    except Exception as e:
                        logger.error(f"处理文件时出错: {e}", exc_info=True)
                        yield event.plain_result(f"处理文件时发生错误: {str(e)}")
                        del self.user_waiting_file[user_id]
                        return

            if not file_found:
                # 如果用户发送的不是文件，可能是取消操作
                message_text = event.message_str.strip().lower()
                if message_text in ["取消", "cancel", "quit", "退出"]:
                    yield event.plain_result("已取消添加人格操作。")
                    del self.user_waiting_file[user_id]

        # 处理等待切换确认的用户
        if user_id in self.user_waiting_switch:
            waiting_info = self.user_waiting_switch[user_id]
            if waiting_info["session_id"] != session_id:
                return

            # 检查是否超时
            if asyncio.get_event_loop().time() - waiting_info.get("timestamp", 0) > 60:
                yield event.plain_result("切换确认超时，未切换人格。")
                del self.user_waiting_switch[user_id]
                return

            message_text = event.message_str.strip().lower()
            if message_text in ["是", "yes", "y", "确认", "确认切换"]:
                # 切换人格
                umo = event.unified_msg_origin
                cid = await self.context.conversation_manager.get_curr_conversation_id(
                    umo
                )

                if not cid:
                    yield event.plain_result(
                        "当前没有对话，无法切换人格。请先开始对话或使用 /new 创建一个对话。"
                    )
                else:
                    await self.context.conversation_manager.update_conversation_persona_id(
                        umo, waiting_info["persona_name"]
                    )
                    yield event.plain_result(
                        f"已切换至人格: {waiting_info['persona_name']}。建议使用 /reset 清空上下文。"
                    )

                del self.user_waiting_switch[user_id]
            else:
                yield event.plain_result("未切换人格。")
                del self.user_waiting_switch[user_id]

    def _parse_markdown(self, markdown_content: str) -> str:
        """解析 markdown 文件，提取提示词内容

        策略：
        1. 如果文件以代码块包裹，提取代码块内容
        2. 否则，提取整个文件内容（去除markdown格式）
        3. 去除首尾空白
        """
        content = markdown_content.strip()

        # 检查是否被代码块包裹
        if content.startswith("```") and content.endswith("```"):
            lines = content.split("\n")
            # 移除第一行（```或```language）
            if len(lines) > 1:
                lines = lines[1:]
            # 移除最后一行（```）
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            content = "\n".join(lines)

        # 移除markdown格式（简单处理）
        # 移除标题标记
        lines = content.split("\n")
        cleaned_lines = []
        for line in lines:
            # 跳过标题行（以#开头）
            if line.strip().startswith("#"):
                continue
            # 移除列表标记
            if line.strip().startswith("- ") or line.strip().startswith("* "):
                line = line.strip()[2:]
            cleaned_lines.append(line)

        content = "\n".join(cleaned_lines).strip()
        return content

    async def _timeout_file_wait(self, user_id: str, timeout: float):
        """文件等待超时处理"""
        await asyncio.sleep(timeout)
        if user_id in self.user_waiting_file:
            del self.user_waiting_file[user_id]
            # 注意：这里无法发送消息，因为 event 不在作用域内
            # 超时消息将在用户下次发送消息时显示

    async def _timeout_switch_wait(self, user_id: str, timeout: float):
        """切换确认等待超时处理"""
        await asyncio.sleep(timeout)
        if user_id in self.user_waiting_switch:
            del self.user_waiting_switch[user_id]
            # 注意：这里无法发送消息，因为 event 不在作用域内
            # 超时消息将在用户下次发送消息时显示
