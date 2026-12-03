// 后端地址：开发环境来自 .env（完整地址），生产环境来自 .env.production（空字符串 = 同源相对路径）
export const API = import.meta.env.VITE_API_BASE ?? "";
