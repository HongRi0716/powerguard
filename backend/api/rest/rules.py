"""
规则管理 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import logging
import yaml
from pathlib import Path

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rules", tags=["rules"])

# 全局配置路径
alerts_config_path = None


def init_rules_service(config_path: str):
    """初始化规则服务"""
    global alerts_config_path
    alerts_config_path = config_path
    logger.info(f"规则服务初始化，配置路径: {config_path}")


class RuleCreate(BaseModel):
    """创建规则请求"""
    rule_id: str  # 规则ID，如 unauthorized_entry
    enabled: bool = True
    event_type: str  # 事件类型
    alert_level: str = "INFO"  # CRITICAL, WARN, INFO
    message_template: str  # 消息模板
    conditions: Optional[Dict[str, Any]] = None  # 额外的条件配置
    actions: Optional[Dict[str, Any]] = None  # 动作配置


class RuleUpdate(BaseModel):
    """更新规则请求"""
    enabled: Optional[bool] = None
    event_type: Optional[str] = None
    alert_level: Optional[str] = None
    message_template: Optional[str] = None
    conditions: Optional[Dict[str, Any]] = None
    actions: Optional[Dict[str, Any]] = None


def load_rules() -> Dict[str, Any]:
    """加载规则配置"""
    if not alerts_config_path:
        raise HTTPException(status_code=503, detail="规则服务未初始化")

    try:
        config_file = Path(alerts_config_path)
        if not config_file.exists():
            # 创建默认配置
            default_config = {"alert_rules": {}}
            save_rules(default_config)
            return default_config

        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f) or {}

        return config
    except Exception as e:
        logger.error(f"加载规则配置失败: {e}")
        raise HTTPException(status_code=500, detail=f"加载规则配置失败: {str(e)}")


def save_rules(config: Dict[str, Any]) -> bool:
    """保存规则配置"""
    if not alerts_config_path:
        raise HTTPException(status_code=503, detail="规则服务未初始化")

    try:
        config_file = Path(alerts_config_path)
        config_file.parent.mkdir(parents=True, exist_ok=True)

        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)

        logger.info(f"规则配置已保存到: {config_file}")
        return True
    except Exception as e:
        logger.error(f"保存规则配置失败: {e}")
        raise HTTPException(status_code=500, detail=f"保存规则配置失败: {str(e)}")


@router.get("/list")
async def list_rules():
    """获取所有规则"""
    try:
        config = load_rules()
        rules = config.get("alert_rules", {})

        # 转换为列表格式
        rules_list = []
        for rule_id, rule_config in rules.items():
            rule_item = {
                "rule_id": rule_id,
                **rule_config
            }
            rules_list.append(rule_item)

        return {
            "status": "success",
            "count": len(rules_list),
            "rules": rules_list
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取规则列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{rule_id}")
async def get_rule(rule_id: str):
    """获取单个规则详情"""
    try:
        config = load_rules()
        rules = config.get("alert_rules", {})

        if rule_id not in rules:
            raise HTTPException(status_code=404, detail=f"未找到规则: {rule_id}")

        rule = {"rule_id": rule_id, **rules[rule_id]}

        return {
            "status": "success",
            "rule": rule
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取规则详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/create")
async def create_rule(rule: RuleCreate):
    """创建新规则"""
    try:
        config = load_rules()

        if "alert_rules" not in config:
            config["alert_rules"] = {}

        # 检查规则是否已存在
        if rule.rule_id in config["alert_rules"]:
            raise HTTPException(
                status_code=400, detail=f"规则 {rule.rule_id} 已存在")

        # 创建规则配置
        rule_config = {
            "enabled": rule.enabled,
            "event_type": rule.event_type,
            "alert_level": rule.alert_level,
            "message_template": rule.message_template
        }

        if rule.conditions:
            rule_config["conditions"] = rule.conditions
        if rule.actions:
            rule_config["actions"] = rule.actions

        # 添加规则
        config["alert_rules"][rule.rule_id] = rule_config

        # 保存配置
        save_rules(config)

        return {
            "status": "success",
            "message": f"成功创建规则: {rule.rule_id}",
            "rule_id": rule.rule_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{rule_id}")
async def update_rule(rule_id: str, rule: RuleUpdate):
    """更新规则"""
    try:
        config = load_rules()

        if "alert_rules" not in config:
            config["alert_rules"] = {}

        if rule_id not in config["alert_rules"]:
            raise HTTPException(status_code=404, detail=f"未找到规则: {rule_id}")

        # 更新规则配置
        rule_config = config["alert_rules"][rule_id]
        update_data = rule.dict(exclude_unset=True)

        for key, value in update_data.items():
            rule_config[key] = value

        # 保存配置
        save_rules(config)

        return {
            "status": "success",
            "message": f"成功更新规则: {rule_id}",
            "rule": {"rule_id": rule_id, **rule_config}
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{rule_id}")
async def delete_rule(rule_id: str):
    """删除规则"""
    try:
        config = load_rules()

        if "alert_rules" not in config:
            config["alert_rules"] = {}

        if rule_id not in config["alert_rules"]:
            raise HTTPException(status_code=404, detail=f"未找到规则: {rule_id}")

        # 删除规则
        del config["alert_rules"][rule_id]

        # 保存配置
        save_rules(config)

        return {
            "status": "success",
            "message": f"已删除规则: {rule_id}"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除规则失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{rule_id}/toggle")
async def toggle_rule(rule_id: str):
    """切换规则启用/禁用状态"""
    try:
        config = load_rules()

        if "alert_rules" not in config:
            config["alert_rules"] = {}

        if rule_id not in config["alert_rules"]:
            raise HTTPException(status_code=404, detail=f"未找到规则: {rule_id}")

        # 切换启用状态
        rule_config = config["alert_rules"][rule_id]
        rule_config["enabled"] = not rule_config.get("enabled", True)

        # 保存配置
        save_rules(config)

        return {
            "status": "success",
            "message": f"规则 {rule_id} 已{'启用' if rule_config['enabled'] else '禁用'}",
            "enabled": rule_config["enabled"]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"切换规则状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
