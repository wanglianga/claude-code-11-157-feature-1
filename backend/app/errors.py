"""业务错误类型（独立模块，避免服务模块之间循环导入）。"""


class WorkflowError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status
