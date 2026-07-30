class ModuleTemplate:
    """ROBIN 工具箱最小模块模板。构造和 status 必须只读。"""

    def __init__(self, context):
        self.context = context
        self.config_store = context["config_store"]

    def status(self):
        return {"state": "disabled", "label": "未启用", "detail": "示例模块未修改系统"}

    def enable(self):
        return {"ok": True, "message": "请在这里实现显式启用逻辑", "status": self.status()}

    def disable(self):
        return {"ok": True, "message": "请在这里实现仅清理自有资源的逻辑", "status": self.status()}

    def get_config(self):
        return self.config_store.load("module_template", {"example": "value"})

    def set_config(self, config):
        self.config_store.save("module_template", config)
        return {"ok": True, "config": config}

    def details(self):
        return {"summary": "模块模板", "safety": "status/构造函数只读；写操作必须由用户显式触发。"}
