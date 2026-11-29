package com.steamdw.common;

/**
 * 读写分离上下文：GET 请求走从库，写请求走主库。
 * 由 ReadWriteInterceptor 在请求进入时设置，请求结束时清理。
 */
public final class ReadWriteContext {
    private static final ThreadLocal<Boolean> READ_ONLY = ThreadLocal.withInitial(() -> Boolean.FALSE);

    private ReadWriteContext() {
    }

    public static boolean isReadOnly() {
        return READ_ONLY.get();
    }

    public static void setReadOnly(boolean readOnly) {
        READ_ONLY.set(readOnly);
    }

    public static void clear() {
        READ_ONLY.remove();
    }
}
