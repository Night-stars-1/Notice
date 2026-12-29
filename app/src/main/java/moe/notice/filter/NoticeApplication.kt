package moe.notice.filter

import android.app.Application
import android.content.ComponentCallbacks2
import android.content.Intent
import io.github.libxposed.service.XposedService
import io.github.libxposed.service.XposedServiceHelper
import moe.notice.filter.ai.SemanticEngineHolder
import moe.notice.filter.xposed.LogSink

class NoticeApplication : Application(), XposedServiceHelper.OnServiceListener {
    private val isAiProcess: Boolean by lazy {
        getProcessName().endsWith(":ai")
    }

    override fun onCreate() {
        super.onCreate()
        if (isAiProcess) return
        XposedServiceHelper.registerListener(this)
        // system_server 会在我们未运行时缓冲通知日志；现在请求刷出。
        sendBroadcast(Intent(LogSink.ACTION_FLUSH))
    }

    @Suppress("DEPRECATION")
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (isAiProcess && level >= ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW) {
            SemanticEngineHolder.release()
        }
    }

    override fun onServiceBind(service: XposedService) = ModuleStatus.onServiceBound(service)

    override fun onServiceDied(service: XposedService) = ModuleStatus.onServiceDied()
}
