# Gunicorn 生产环境基础配置
#
# 适用基线：
#   - Linux／UNIX
#   - Django／Flask 等 WSGI 应用
#   - Gunicorn 与同机 Nginx 配合，Nginx 负责 HTTPS、静态文件和请求缓冲
#   - 由 systemd、Docker 或 Kubernetes 负责守护进程，不使用 Gunicorn 后台模式
#
# 启动示例：
#   gunicorn --config /srv/myapp/gunicorn.conf.py myproject.wsgi:application
# Flask 示例：
#   gunicorn --config /srv/myapp/gunicorn.conf.py app:app
# FastAPI／Starlette：
#   将 GUNICORN_WORKER_CLASS 设置为 asgi；threads 对 ASGI Worker 无效。
#
# 注意：本文件中的 GUNICORN_* 环境变量是本配置自定义的覆盖入口，
# 不是要求所有部署平台都必须提供。未设置时使用下面的默认值

import os


def _env_int(name, default):
    """读取整数配置值非法时直接报错"""
    return int(os.getenv(name, str(default)))


# =============================================================================
# 一、监听地址与连接队列
# =============================================================================

# 对外监听的地址
#
# 默认 127.0.0.1:8000 表示只允许本机访问，适合 Nginx 与 Gunicorn 同机部署，
# 可以避免公网绕过 Nginx 直接访问 Gunicorn
#
# Docker 容器通常需要改为 0.0.0.0:8000，否则容器外可能无法访问：
#   GUNICORN_BIND=0.0.0.0:8000
#
# 也支持 UNIX Socket，例如：
#   GUNICORN_BIND=unix:/run/myapp/gunicorn.sock
# 使用 Socket 时，必须同时处理目录、文件权限以及 Nginx 用户的访问权限。
bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")

# 等待服务的连接队列上限
#
# 它不是 Worker 数，也不会提高应用的实际处理能力。Worker 全部繁忙时，
# 新连接可以先在队列中等待；队列满后，客户端可能连接失败
# 调大 backlog 不能解决慢 SQL、下游阻塞或 Worker 不足等根本问题
backlog = _env_int("GUNICORN_BACKLOG", 2048)


# =============================================================================
# 二、Worker 进程、线程与并发
# =============================================================================

# Worker 进程数，默认 4 只是一个保守起点，不是所有机器的最优值
#
# 经典同步 Worker 估算公式是 2 × CPU 核数 + 1，但仍需根据实际内存、
# CPU 配额、请求类型和数据库容量压测调整
#
# 估算内存时至少考虑：workers × 单 Worker 实际内存
# 容器中不要直接相信宿主机 CPU 核数，应以容器 CPU quota 为准
# 数据库还要能承受所有 Worker、连接池及其他服务形成的总连接数
workers = _env_int("GUNICORN_WORKERS", 4)

# Worker 类型
#
# sync（默认）：
#   每个 Worker 同时处理一个请求，行为最简单、最容易排查
#   适合普通 Django／Flask 同步应用，前面应有能缓冲慢客户端的 Nginx
#
# gthread：
#   多进程加多线程，适合经常等待数据库、Redis 或外部 API 的同步应用
#   使用时应同时设置 GUNICORN_WORKER_CLASS=gthread 和 GUNICORN_THREADS，
#   并确认应用的共享状态、第三方库和自定义客户端具有线程安全性
#
# gevent：
#   使用 Greenlet 协作式调度处理大量 I/O 等待，但需要验证数据库驱动、
#   HTTP 客户端及其他扩展与猴子补丁的兼容性，不建议未压测直接启用
#
# asgi：
#   用于 FastAPI、Starlette、Quart 等 ASGI 应用；不要把普通 Flask WSGI
#   应用直接交给 ASGI Worker
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "sync")

# 每个 gthread Worker 的请求线程数
#
# sync 下保持 1。切换为 gthread 时可从 2～4 开始压测，例如：
#   GUNICORN_WORKER_CLASS=gthread
#   GUNICORN_THREADS=4
#
# gthread 的粗略请求处理位置为 workers × threads，但不代表吞吐量一定
# 按相同比例增长。CPython 线程也不能让纯 Python CPU 计算简单实现多核加速。
# 注意：sync Worker 下把 threads 设置为大于 1 会使 Gunicorn 自动改用 gthread，
# 因此建议显式同时设置 worker_class，避免实际模型与预期不一致
threads = _env_int("GUNICORN_THREADS", 1)

# 单个 Worker 允许的最大客户端连接数，主要影响 gthread、gevent 和 ASGI 等模型
#
# 这是连接容量上限，不代表单个 Worker 能稳定处理这么多活动请求。
# 实际容量仍受 CPU、内存、文件描述符、数据库和下游服务限制。
# sync Worker 一次处理一个请求，此选项不是它的主要并发控制手段。
worker_connections = _env_int("GUNICORN_WORKER_CONNECTIONS", 1000)

# Worker 处理指定数量的请求后自动回收并重建
#
# 用于缓解长期运行后的内存膨胀或某些难以立即定位的资源泄漏
# 0 表示关闭。这里的 2000 是起始值，应结合请求量和 Worker 重启频率调整
# 它只能缓解问题，不能代替内存泄漏排查
max_requests = _env_int("GUNICORN_MAX_REQUESTS", 2000)

# 给 max_requests 增加随机抖动
#
# 例如 max_requests=2000、max_requests_jitter=200 时，各 Worker 的实际回收
# 阈值会带有随机差异，避免所有 Worker 同时重启造成瞬时容量下降。
# 设为 0 表示不添加抖动。
max_requests_jitter = _env_int("GUNICORN_MAX_REQUESTS_JITTER", 200)


# =============================================================================
# 三、超时与连接保活
# =============================================================================

# Worker 心跳静默超时，单位为秒
#
# Master 会认为长时间没有心跳的 Worker 已失去响应，并将其杀死、重建
# 对 sync Worker，慢请求、死锁或阻塞调用经常表现为 WORKER TIMEOUT
# 对非 sync Worker，它更接近 Worker 是否仍能正常通信的判断，不一定等于
# 单个请求必须在 30 秒内完成
#
# 不要为了掩盖慢 SQL 或长任务而盲目调大。长任务应转移到 Celery、RQ 等系统。
# 设置为 0 会禁用该超时，生产环境通常不建议。
timeout = _env_int("GUNICORN_TIMEOUT", 30)

# 平滑停止或重载时，旧 Worker 完成现有请求的最长等待时间，单位为秒。
# 超过该时间仍未结束的 Worker 会被强制终止。
#
# systemd 的 TimeoutStopSec、Docker／Kubernetes 的停止宽限期应大于该值，
# 否则外层平台可能先强制杀死 Gunicorn。
graceful_timeout = _env_int("GUNICORN_GRACEFUL_TIMEOUT", 30)

# Keep-Alive 空闲连接等待下一请求的时间，单位为秒。
# 它不是接口执行超时。
#
# sync Worker 不支持持久连接，会忽略此配置；gthread、gevent、ASGI 等场景
# 可根据 Nginx 或负载均衡器的连接复用策略调整。
keepalive = _env_int("GUNICORN_KEEPALIVE", 5)


# =============================================================================
# 四、应用加载、开发重载与进程模式
# =============================================================================

# 是否在 fork Worker 之前加载应用。
#
# False 是更稳妥的通用基线：
#   - 每个 Worker 独立加载应用，避免继承 Master 中已建立的数据库连接、Socket、
#     文件锁或后台线程。
#   - 使用 HUP 重载时，应用代码也可以按非预加载模式重新加载。
#
# True 可能通过 Copy-on-Write 共享部分内存并加快 Worker 启动，但必须检查
# 所有连接、锁和线程的初始化时机。启用后不能假设普通 HUP 会重新加载应用代码。
preload_app = False

# 代码变更后自动重启 Worker，仅用于开发。
#
# 生产环境必须保持 False：它不适合作为发布机制，与 preload_app 不兼容，
# 而且在某些加载失败场景下可能向客户端暴露完整异常和堆栈。
reload = False

# 是否转入后台运行。
#
# 使用 systemd、Supervisor、Docker 或 Kubernetes 时必须保持 False。
# 这些平台需要直接管理前台 Master 进程；双重守护化会导致状态监控、日志收集、
# 停止信号和自动重启出现异常。
daemon = False


# =============================================================================
# 五、访问日志、错误日志与应用输出
# =============================================================================

# 访问日志输出位置。
#
# "-" 表示 stdout，便于 Docker、Kubernetes 或 journald 统一采集。
# 默认不开启访问日志，因此这里显式设置为 "-"。
# 传统文件部署可改为 /var/log/myapp/access.log，但必须处理写权限和日志轮转。
accesslog = "-"

# Gunicorn 自身错误日志输出位置
# "-" 表示 stderr。容器和 systemd 环境通常保持该值
errorlog = "-"

# Gunicorn 自身日志级别。
#
# 生产环境推荐 info；debug 只用于短期排障，不建议长期开启
# 调整 loglevel 不会替代 accesslog：没有开启 accesslog 时，仍不会有完整的
# 逐请求访问日志
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info").lower()

# 访问日志格式。
#
# remote：直接连接 Gunicorn 的地址；同机 Nginx 场景下可能是 127.0.0.1
# xff：X-Forwarded-For 请求头，用于观察代理传递的客户端地址链
# time：请求时间
# request：方法、路径和协议，可能包含 URL 查询参数
# status：HTTP 状态码
# bytes：响应体大小
# duration_ms：请求处理耗时，单位毫秒
# pid：处理请求的 Worker PID
# request_id：Nginx 等代理传入的 X-Request-ID，用于串联各层日志
# referer／agent：Referer 和 User-Agent
#
# Nginx 应配置：
#   proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
#   proxy_set_header X-Forwarded-Proto $scheme;
#   proxy_set_header X-Request-ID $request_id;
#
# 安全提示：request 可能带查询字符串，避免把密码、令牌等敏感信息放入 URL
# 不要直接记录 Authorization、Cookie、密码或完整请求／响应体
access_log_format = (
    'remote=%(h)s '
    'xff=%({x-forwarded-for}i)s '
    'time=%(t)s '
    'request="%(r)s" '
    'status=%(s)s '
    'bytes=%(b)s '
    'duration_ms=%(M)s '
    'pid=%(p)s '
    'request_id=%({x-request-id}i)s '
    'referer="%(f)s" '
    # 'agent="%(a)s"'
)

# 是否把应用的 stdout／stderr 重定向到 Gunicorn 错误日志
#
# 保持 False，推荐 Django／Flask／FastAPI 使用自己的 logging 配置记录业务事件、
# 异常堆栈和 request_id。
# 如果遗留代码大量依赖 print()，可临时设为 True，但不要把它当作长期日志方案
capture_output = False


# =============================================================================
# 六、反向代理信任边界
# =============================================================================

# 哪些代理 IP 或网段可以向 Gunicorn 传递受信任的 X-Forwarded-* 安全请求头
#
# 默认只信任本机 IPv4／IPv6 回环地址，适合同机 Nginx
# 如果 Nginx 或负载均衡器在其他机器，应改成其明确 IP 或网段，例如：
#   GUNICORN_FORWARDED_ALLOW_IPS=10.0.0.10,10.0.0.11
#   GUNICORN_FORWARDED_ALLOW_IPS=10.20.0.0/16
#
# 不要在客户端可以绕过代理直连 Gunicorn 时设置为 "*"，否则可能伪造客户端
# 地址或 HTTPS 相关信息。使用 "*" 的前提是网络层已确保只有可信代理可访问
forwarded_allow_ips = os.getenv(
    "GUNICORN_FORWARDED_ALLOW_IPS",
    "127.0.0.1,::1",
)


# =============================================================================
# 七、HTTP 请求解析安全限制
# =============================================================================

# 请求行的最大字节数，请求行包含方法、URI 和协议版本
# 默认 4094。0 表示不限制，但不建议为了绕过 414 就设为 0
# 如果正常业务确有长 URL，应先检查是否错误地把大量数据放进了查询参数
limit_request_line = _env_int("GUNICORN_LIMIT_REQUEST_LINE", 4094)

# 请求中允许的 HTTP Header 字段数量上限
# 默认 100，用于降低异常或恶意请求消耗过多资源的风险
limit_request_fields = _env_int("GUNICORN_LIMIT_REQUEST_FIELDS", 100)

# 单个 HTTP Header 字段允许的最大字节数
# 默认 8190。0 表示不限制，生产环境通常不建议设为 0
# 此选项限制的是请求头，不是上传文件或请求体大小；请求体还应在 Nginx、
# 框架和应用层分别设置限制
limit_request_field_size = _env_int("GUNICORN_LIMIT_REQUEST_FIELD_SIZE", 8190)


# =============================================================================
# 八、本配置有意交给外层系统处理的事项
# =============================================================================
#
# HTTPS：不在这里设置 certfile／keyfile，由 Nginx 或负载均衡器终止 TLS
# 运行用户：不在这里设置 user／group，由 systemd 或容器安全上下文控制
# 工作目录：由 systemd WorkingDirectory、容器 WORKDIR 或启动目录控制
# 环境变量和密钥：由 EnvironmentFile、Secret 或密钥管理系统注入，不写入本文件
# 静态文件：由 Nginx、对象存储或 CDN 提供，不让 Gunicorn 承担静态文件服务
# 后台任务：由 Celery、RQ 等独立系统执行，不占用 Web Worker 长时间运行
# 日志轮转：输出到 stdout／stderr 时交给 journald 或容器平台；如果改写到文件，
#           则配置 logrotate，轮转后向 Master 发送 USR1 重新打开日志
#
# 上线前检查：
#   gunicorn --check-config --config gunicorn.conf.py myproject.wsgi:application
# 查看最终生效配置：
#   gunicorn --print-config --config gunicorn.conf.py myproject.wsgi:application
