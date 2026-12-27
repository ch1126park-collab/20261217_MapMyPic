using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

[assembly: AssemblyVersion("1.1.2.0")]
[assembly: AssemblyFileVersion("1.1.2.0")]

namespace MapMyPic
{
    public static class FolderPicker
    {
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        static extern int SHCreateItemFromParsingName(string pszPath, IntPtr pbc, ref Guid riid, out IShellItem ppv);

        [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
        class FileOpenDialog { }

        [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IFileDialog
        {
            [PreserveSig] int Show(IntPtr parent);
            void SetFileTypes(); void SetFileTypeIndex(); void GetFileTypeIndex(); void Advise(); void Unadvise();
            void SetOptions(uint fos); void GetOptions(out uint fos);
            void SetDefaultFolder(IShellItem psi);
            void SetFolder(IShellItem psi);
            void GetFolder(); void GetCurrentSelection();
            void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
            void GetFileName();
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
            void SetOkButtonLabel(); void SetFileNameLabel();
            void GetResult(out IShellItem ppsi);
            void AddPlace(); void SetDefaultExtension(); void Close(); void SetClientGuid();
            void ClearClientData();
        }

        [ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellItem
        {
            void BindToHandler(); void GetParent();
            void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);
        }

        public static void LogDebug(string msg)
        {
            try
            {
                string logDir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "logs");
                if (!Directory.Exists(logDir)) Directory.CreateDirectory(logDir);
                string logPath = Path.Combine(logDir, "MapMyPic_" + DateTime.Now.ToString("yyyyMMdd") + ".log");
                File.AppendAllText(logPath, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg + Environment.NewLine, Encoding.UTF8);
            }
            catch { }
        }

        public static string Pick(string initialDir)
        {
            string result = "";
            LogDebug("Pick start: initialDir=[" + initialDir + "] exists=" + Directory.Exists(initialDir ?? ""));
            Thread t = new Thread(() =>
            {
                try
                {
                    IFileDialog dlg = (IFileDialog)new FileOpenDialog();
                    uint opts;
                    dlg.GetOptions(out opts);
                    dlg.SetOptions(opts | 0x20 | 0x40);
                    dlg.SetTitle("사진 폴더 선택");
                    if (!string.IsNullOrEmpty(initialDir) && Directory.Exists(initialDir))
                    {
                        Guid iid = new Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe");
                        string trimmed = initialDir.TrimEnd('\\', '/');
                        string parentDir = Path.GetDirectoryName(trimmed);
                        string folderName = Path.GetFileName(trimmed);
                        string openDir = (!string.IsNullOrEmpty(parentDir) && Directory.Exists(parentDir)) ? parentDir : trimmed;
                        LogDebug("Pick resolved: trimmed=[" + trimmed + "] parentDir=[" + parentDir + "] folderName=[" + folderName + "] openDir=[" + openDir + "]");
                        IShellItem folderItem;
                        int hr = SHCreateItemFromParsingName(openDir, IntPtr.Zero, ref iid, out folderItem);
                        LogDebug("SHCreateItemFromParsingName hr=" + hr);
                        if (hr == 0)
                        {
                            dlg.SetDefaultFolder(folderItem);
                            dlg.SetFolder(folderItem);
                            if (!string.IsNullOrEmpty(folderName) && openDir != trimmed)
                            {
                                dlg.SetFileName(folderName);
                                LogDebug("Called SetFileName([" + folderName + "])");
                            }
                        }
                    }
                    using (System.Windows.Forms.Form owner = new System.Windows.Forms.Form())
                    {
                        owner.TopMost = true;
                        owner.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
                        owner.Width = 0;
                        owner.Height = 0;
                        owner.ShowInTaskbar = false;
                        owner.Opacity = 0;
                        owner.Show();
                        owner.Activate();
                        int showHr = dlg.Show(owner.Handle);
                        LogDebug("dlg.Show hr=" + showHr);
                        if (showHr == 0)
                        {
                            IShellItem item;
                            dlg.GetResult(out item);
                            string path;
                            item.GetDisplayName(0x80058000, out path);
                            result = path ?? "";
                        }
                        owner.Close();
                    }
                }
                catch (Exception ex)
                {
                    LogDebug("Pick exception: " + ex);
                }
            });
            t.SetApartmentState(ApartmentState.STA);
            t.Start();
            t.Join();
            LogDebug("Pick end: result=[" + result + "]");
            return result;
        }
    }

    public static class Program
    {
        private static readonly JavaScriptSerializer Serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        public const string AppVersion = "1.1.2";
        private static readonly Dictionary<string, byte[]> ThumbCache = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
        private static readonly Queue<string> ThumbCacheOrder = new Queue<string>();
        private static readonly object ThumbCacheLock = new object();
        private const int ThumbCacheMax = 300;

        private static void InvalidateThumbCache(string filePath)
        {
            if (string.IsNullOrEmpty(filePath)) return;
            string prefix = filePath + "|";
            lock (ThumbCacheLock)
            {
                List<string> toRemove = ThumbCache.Keys.Where(k => k.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)).ToList();
                foreach (string k in toRemove) ThumbCache.Remove(k);
            }
        }

        private static byte[] LoadEmbeddedResource(string resourceName)
        {
            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream s = asm.GetManifestResourceStream(resourceName))
            {
                if (s == null) return null;
                using (MemoryStream ms = new MemoryStream())
                {
                    s.CopyTo(ms);
                    return ms.ToArray();
                }
            }
        }

        private static int FindRunningInstance(int startPort, int count)
        {
            for (int port = startPort; port < startPort + count; port++)
            {
                try
                {
                    using (TcpClient client = new TcpClient())
                    {
                        IAsyncResult ar = client.BeginConnect("127.0.0.1", port, null, null);
                        if (!ar.AsyncWaitHandle.WaitOne(50)) continue;
                        client.EndConnect(ar);
                    }
                    HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/health");
                    req.Timeout = 300;
                    using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                    using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                    {
                        string text = sr.ReadToEnd();
                        if (text.Contains("MapMyPic")) return port;
                    }
                }
                catch { }
            }
            return -1;
        }

        private static int FindFreePort(int startPort, int count)
        {
            for (int port = startPort; port < startPort + count; port++)
            {
                try
                {
                    TcpListener listener = new TcpListener(IPAddress.Loopback, port);
                    listener.Start();
                    listener.Stop();
                    return port;
                }
                catch { }
            }
            return startPort;
        }

        private static void SendJson(HttpListenerResponse resp, object payload, int statusCode)
        {
            byte[] data = Encoding.UTF8.GetBytes(Serializer.Serialize(payload));
            resp.StatusCode = statusCode;
            resp.ContentType = "application/json; charset=utf-8";
            resp.ContentLength64 = data.Length;
            resp.OutputStream.Write(data, 0, data.Length);
            resp.Close();
        }

        private static void SendBytes(HttpListenerResponse resp, byte[] data, string contentType, int statusCode, string cacheControl)
        {
            resp.StatusCode = statusCode;
            resp.ContentType = contentType;
            if (!string.IsNullOrEmpty(cacheControl)) resp.AddHeader("Cache-Control", cacheControl);
            resp.ContentLength64 = data.Length;
            resp.OutputStream.Write(data, 0, data.Length);
            resp.Close();
        }

        private static string GetQueryParam(HttpListenerRequest req, string key, string fallback)
        {
            string rawQuery = req.RawUrl;
            int qIdx = rawQuery.IndexOf('?');
            if (qIdx < 0) return fallback;
            string[] pairs = rawQuery.Substring(qIdx + 1).Split('&');
            foreach (string pair in pairs)
            {
                if (string.IsNullOrEmpty(pair)) continue;
                int eqIdx = pair.IndexOf('=');
                string k = eqIdx >= 0 ? pair.Substring(0, eqIdx) : pair;
                string v = eqIdx >= 0 ? pair.Substring(eqIdx + 1) : "";
                string decodedKey = Uri.UnescapeDataString(k.Replace('+', ' '));
                if (string.Equals(decodedKey, key, StringComparison.Ordinal))
                {
                    return Uri.UnescapeDataString(v.Replace('+', ' '));
                }
            }
            return fallback;
        }

        private static void HandleRequest(HttpListenerContext ctx)
        {
            HttpListenerRequest req = ctx.Request;
            HttpListenerResponse resp = ctx.Response;
            try
            {
                string route = req.Url.AbsolutePath;
                if (req.HttpMethod == "GET")
                {
                    if (route == "/")
                    {
                        byte[] html = LoadEmbeddedResource("index.html");
                        if (html == null) html = Encoding.UTF8.GetBytes("<h1>MapMyPic</h1>");
                        SendBytes(resp, html, "text/html; charset=utf-8", 200, null);
                        return;
                    }
                    if (route == "/favicon.ico")
                    {
                        byte[] ico = LoadEmbeddedResource("app.ico");
                        if (ico == null) { SendJson(resp, new { detail = "Not found" }, 404); return; }
                        SendBytes(resp, ico, "image/x-icon", 200, null);
                        return;
                    }
                    if (route == "/api/health")
                    {
                        SendJson(resp, new { app = "MapMyPic", version = AppVersion }, 200);
                        return;
                    }
                    if (route == "/api/open-logs")
                    {
                        try
                        {
                            string logDir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "logs");
                            if (!Directory.Exists(logDir)) Directory.CreateDirectory(logDir);
                            Process.Start(new ProcessStartInfo("explorer.exe", logDir) { UseShellExecute = true });
                            SendJson(resp, new { ok = true, path = logDir }, 200);
                        }
                        catch (Exception ex)
                        {
                            SendJson(resp, new { ok = false, detail = ex.Message }, 500);
                        }
                        return;
                    }
                    if (route == "/api/reveal-file")
                    {
                        string path = GetQueryParam(req, "path", "");
                        if (string.IsNullOrEmpty(path) || !File.Exists(path))
                        {
                            SendJson(resp, new { ok = false, detail = "파일을 찾을 수 없습니다." }, 404);
                            return;
                        }
                        try
                        {
                            Process.Start(new ProcessStartInfo("explorer.exe", "/select,\"" + path + "\"") { UseShellExecute = true });
                            SendJson(resp, new { ok = true }, 200);
                        }
                        catch (Exception ex)
                        {
                            SendJson(resp, new { ok = false, detail = ex.Message }, 500);
                        }
                        return;
                    }
                    if (route == "/api/browse")
                    {
                        string target = GetQueryParam(req, "path", "");
                        List<string> drives = DriveInfo.GetDrives()
                            .Where(d => d.IsReady)
                            .Select(d => d.RootDirectory.FullName)
                            .ToList();

                        if (string.IsNullOrEmpty(target) || !Directory.Exists(target))
                        {
                            SendJson(resp, new
                            {
                                current = "",
                                parent = "",
                                drives = drives,
                                dirs = new List<object>(),
                                jpegs = new List<object>(),
                                total_jpegs = 0
                            }, 200);
                            return;
                        }

                        string trimmed = target.TrimEnd('\\', '/');
                        if (trimmed.Length == 2 && trimmed[1] == ':') trimmed += "\\";
                        string parent = "";
                        try
                        {
                            DirectoryInfo di = Directory.GetParent(trimmed);
                            if (di != null) parent = di.FullName;
                        }
                        catch { }
                        if (string.IsNullOrEmpty(parent) && trimmed.Length > 3)
                        {
                            int lastSep = trimmed.LastIndexOfAny(new char[] { '\\', '/' });
                            if (lastSep > 0)
                            {
                                parent = trimmed.Substring(0, lastSep);
                                if (parent.Length == 2 && parent[1] == ':') parent += "\\";
                            }
                        }

                        List<object> dirs = new List<object>();
                        try
                        {
                            foreach (string d in Directory.EnumerateDirectories(trimmed).OrderBy(x => x, StringComparer.OrdinalIgnoreCase))
                            {
                                string name = Path.GetFileName(d);
                                if (string.IsNullOrEmpty(name) || name.StartsWith(".")) continue;
                                dirs.Add(new { name = name, path = d });
                            }
                        }
                        catch { }

                        List<string> allJpgs = new List<string>();
                        try
                        {
                            allJpgs = Directory.EnumerateFiles(trimmed)
                                .Where(f =>
                                {
                                    string ext = Path.GetExtension(f);
                                    return ext.Equals(".jpg", StringComparison.OrdinalIgnoreCase) || ext.Equals(".jpeg", StringComparison.OrdinalIgnoreCase);
                                })
                                .OrderBy(x => x, StringComparer.OrdinalIgnoreCase)
                                .ToList();
                        }
                        catch { }

                        List<object> jpegs = allJpgs.Take(60)
                            .Select(f => (object)new { name = Path.GetFileName(f), path = f })
                            .ToList();

                        SendJson(resp, new
                        {
                            current = trimmed,
                            parent = parent,
                            drives = drives,
                            dirs = dirs,
                            jpegs = jpegs,
                            total_jpegs = allJpgs.Count
                        }, 200);
                        return;
                    }
                    if (route == "/api/pick-folder")
                    {
                        string current = GetQueryParam(req, "current", "");
                        string picked = FolderPicker.Pick(current);
                        SendJson(resp, new { folder = picked }, 200);
                        return;
                    }
                    if (route == "/api/photos")
                    {
                        string folder = GetQueryParam(req, "folder", "");
                        bool recursive = GetQueryParam(req, "recursive", "false").Equals("true", StringComparison.OrdinalIgnoreCase);
                        if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder))
                        {
                            SendJson(resp, new { detail = "유효한 폴더 경로가 아닙니다." }, 400);
                            return;
                        }
                        List<PhotoItem> photos = ExifService.ScanFolder(folder, recursive);
                        SendJson(resp, new { folder = folder, photos = photos }, 200);
                        return;
                    }
                    if (route == "/api/photo-file")
                    {
                        string path = GetQueryParam(req, "path", "");
                        if (string.IsNullOrEmpty(path) || !File.Exists(path))
                        {
                            SendJson(resp, new { detail = "파일을 찾을 수 없습니다." }, 404);
                            return;
                        }
                        byte[] data = File.ReadAllBytes(path);
                        SendBytes(resp, data, "image/jpeg", 200, null);
                        return;
                    }
                    if (route == "/api/thumb")
                    {
                        string path = GetQueryParam(req, "path", "");
                        int size = 180;
                        int.TryParse(GetQueryParam(req, "size", "180"), out size);
                        if (size < 48) size = 48;
                        if (size > 400) size = 400;
                        if (string.IsNullOrEmpty(path) || !File.Exists(path))
                        {
                            SendJson(resp, new { detail = "파일을 찾을 수 없습니다." }, 404);
                            return;
                        }
                        try
                        {
                            string cacheKey = path + "|" + size;
                            lock (ThumbCacheLock)
                            {
                                byte[] cached;
                                if (ThumbCache.TryGetValue(cacheKey, out cached))
                                {
                                    SendBytes(resp, cached, "image/jpeg", 200, "public, max-age=3600");
                                    return;
                                }
                            }

                            using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
                            using (Image img = Image.FromStream(fs, false, false))
                            {
                                // Fast path: return embedded EXIF thumbnail (0x501B) directly without full JPEG decode.
                                const int TagThumbnailData = 0x501B;
                                if (img.PropertyIdList.Contains(TagThumbnailData))
                                {
                                    byte[] thumbBytes = img.GetPropertyItem(TagThumbnailData).Value;
                                    if (thumbBytes != null && thumbBytes.Length > 2 && thumbBytes[0] == 0xFF && thumbBytes[1] == 0xD8)
                                    {
                                        lock (ThumbCacheLock)
                                        {
                                            if (!ThumbCache.ContainsKey(cacheKey))
                                            {
                                                if (ThumbCacheOrder.Count >= ThumbCacheMax)
                                                {
                                                    string oldKey = ThumbCacheOrder.Dequeue();
                                                    ThumbCache.Remove(oldKey);
                                                }
                                                ThumbCache[cacheKey] = thumbBytes;
                                                ThumbCacheOrder.Enqueue(cacheKey);
                                            }
                                        }
                                        SendBytes(resp, thumbBytes, "image/jpeg", 200, "public, max-age=3600");
                                        return;
                                    }
                                }

                                double ratio = Math.Min((double)size / img.Width, (double)size / img.Height);
                                int w = Math.Max(1, (int)Math.Round(img.Width * ratio));
                                int h = Math.Max(1, (int)Math.Round(img.Height * ratio));
                                using (Bitmap thumb = new Bitmap(w, h))
                                using (Graphics g = Graphics.FromImage(thumb))
                                using (MemoryStream ms = new MemoryStream())
                                {
                                    g.CompositingQuality = System.Drawing.Drawing2D.CompositingQuality.HighSpeed;
                                    g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.Low;
                                    g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.HighSpeed;
                                    g.DrawImage(img, 0, 0, w, h);
                                    thumb.Save(ms, ImageFormat.Jpeg);
                                    byte[] outBytes = ms.ToArray();
                                    lock (ThumbCacheLock)
                                    {
                                        if (!ThumbCache.ContainsKey(cacheKey))
                                        {
                                            if (ThumbCacheOrder.Count >= ThumbCacheMax)
                                            {
                                                string oldKey = ThumbCacheOrder.Dequeue();
                                                ThumbCache.Remove(oldKey);
                                            }
                                            ThumbCache[cacheKey] = outBytes;
                                            ThumbCacheOrder.Enqueue(cacheKey);
                                        }
                                    }
                                    SendBytes(resp, outBytes, "image/jpeg", 200, "public, max-age=3600");
                                    return;
                                }
                            }
                        }
                        catch
                        {
                            SendJson(resp, new { detail = "썸네일을 생성할 수 없습니다." }, 404);
                            return;
                        }
                    }
                    SendJson(resp, new { detail = "Not found" }, 404);
                    return;
                }

                if (req.HttpMethod == "POST")
                {
                    string body;
                    using (StreamReader sr = new StreamReader(req.InputStream, Encoding.UTF8))
                    {
                        body = sr.ReadToEnd();
                    }
                    Dictionary<string, object> dict = string.IsNullOrEmpty(body)
                        ? new Dictionary<string, object>()
                        : Serializer.Deserialize<Dictionary<string, object>>(body);

                    if (route == "/api/estimate")
                    {
                        string folder = dict.ContainsKey("folder") ? Convert.ToString(dict["folder"]) : "";
                        bool recursive = dict.ContainsKey("recursive") && Convert.ToBoolean(dict["recursive"]);
                        List<string> targetFiles = null;
                        if (dict.ContainsKey("files") && dict["files"] is System.Collections.ArrayList)
                        {
                            targetFiles = ((System.Collections.ArrayList)dict["files"]).Cast<object>().Select(x => Convert.ToString(x)).ToList();
                        }
                        if (string.IsNullOrEmpty(folder) || !Directory.Exists(folder))
                        {
                            SendJson(resp, new { detail = "유효한 폴더 경로가 아닙니다." }, 400);
                            return;
                        }
                        List<PhotoItem> photos = ExifService.ScanFolder(folder, recursive);
                        List<EstimateResult> estimates = Estimator.EstimatePhotos(photos, targetFiles);
                        SendJson(resp, new { estimates = estimates, count = estimates.Count }, 200);
                        return;
                    }

                    if (route == "/api/geotag")
                    {
                        System.Collections.ArrayList arr = dict.ContainsKey("files") ? dict["files"] as System.Collections.ArrayList : null;
                        if (arr == null || arr.Count == 0)
                        {
                            SendJson(resp, new { detail = "선택된 파일이 없습니다." }, 400);
                            return;
                        }
                        double lat = dict.ContainsKey("lat") ? Convert.ToDouble(dict["lat"]) : 0.0;
                        double lon = dict.ContainsKey("lon") ? Convert.ToDouble(dict["lon"]) : 0.0;
                        bool overwrite = dict.ContainsKey("overwrite") && Convert.ToBoolean(dict["overwrite"]);
                        string source = dict.ContainsKey("source") && dict["source"] != null ? Convert.ToString(dict["source"]) : "mapmypic";
                        string confidence = dict.ContainsKey("confidence") && dict["confidence"] != null ? Convert.ToString(dict["confidence"]) : null;

                        List<string> updated = new List<string>();
                        int failed = 0;
                        foreach (object item in arr)
                        {
                            string src = Convert.ToString(item);
                            if (!File.Exists(src)) { failed++; continue; }
                            string outPath = overwrite ? src : Path.Combine(Path.GetDirectoryName(src) ?? "", "output", Path.GetFileName(src));
                            try
                            {
                                ExifService.WriteGpsInfo(src, lat, lon, outPath, source, confidence);
                                InvalidateThumbCache(outPath);
                                updated.Add(outPath);
                            }
                            catch (Exception ex)
                            {
                                failed++;
                                FolderPicker.LogDebug("geotag error [" + src + "]: " + ex.Message);
                            }
                        }
                        SendJson(resp, new { updated = updated, count = updated.Count, failed = failed }, 200);
                        return;
                    }

                    if (route == "/api/clear-gps")
                    {
                        System.Collections.ArrayList arr = dict.ContainsKey("files") ? dict["files"] as System.Collections.ArrayList : null;
                        if (arr == null || arr.Count == 0)
                        {
                            SendJson(resp, new { detail = "선택된 파일이 없습니다." }, 400);
                            return;
                        }
                        bool overwrite = dict.ContainsKey("overwrite") && Convert.ToBoolean(dict["overwrite"]);
                        List<string> cleared = new List<string>();
                        int failed = 0;
                        foreach (object item in arr)
                        {
                            string src = Convert.ToString(item);
                            if (!File.Exists(src)) { failed++; continue; }
                            string outPath = overwrite ? src : Path.Combine(Path.GetDirectoryName(src) ?? "", "output", Path.GetFileName(src));
                            try
                            {
                                ExifService.ClearGpsInfo(src, outPath);
                                InvalidateThumbCache(outPath);
                                cleared.Add(outPath);
                            }
                            catch (Exception ex)
                            {
                                failed++;
                                FolderPicker.LogDebug("clear-gps error [" + src + "]: " + ex.Message);
                            }
                        }
                        SendJson(resp, new { cleared = cleared, count = cleared.Count, failed = failed }, 200);
                        return;
                    }

                    if (route == "/api/shutdown")
                    {
                        SendJson(resp, new { status = "shutting_down" }, 200);
                        ThreadPool.QueueUserWorkItem(_ => { Thread.Sleep(300); Environment.Exit(0); });
                        return;
                    }
                }

                SendJson(resp, new { detail = "Not found" }, 404);
            }
            catch (Exception ex)
            {
                try { SendJson(resp, new { detail = ex.Message }, 500); } catch { }
            }
        }

        private static void OpenAppWindow(string url)
        {
            string[] edgePaths = new string[]
            {
                @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                @"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
            };
            string edge = edgePaths.FirstOrDefault(File.Exists);
            if (!string.IsNullOrEmpty(edge))
            {
                string profileDir = Path.Combine(Path.GetTempPath(), "MapMyPic_EdgeProfile");
                string args = "--app=" + url + " --window-size=1320,860 --no-first-run --no-default-browser-check --disable-sync --disable-features=msImplicitSignin,msFRE,msEdgeAccountConsistency --user-data-dir=\"" + profileDir + "\"";
                Stopwatch sw = Stopwatch.StartNew();
                Process p = Process.Start(new ProcessStartInfo(edge, args) { UseShellExecute = false });
                if (p != null)
                {
                    p.WaitForExit();
                    if (sw.Elapsed.TotalSeconds >= 3.0)
                    {
                        Environment.Exit(0);
                    }
                    // Edge handed off to an existing process quickly; keep server alive.
                    Thread.Sleep(Timeout.Infinite);
                }
            }
            Process.Start(url);
            Thread.Sleep(Timeout.Infinite);
        }

        public static void CleanOldLogs(int maxDays)
        {
            try
            {
                string logDir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "logs");
                if (!Directory.Exists(logDir)) return;
                DateTime cutoff = DateTime.Now.AddDays(-maxDays);
                foreach (string file in Directory.GetFiles(logDir, "MapMyPic_*.log"))
                {
                    if (File.GetLastWriteTime(file) < cutoff)
                    {
                        File.Delete(file);
                    }
                }
            }
            catch { }
        }

        [STAThread]
        public static void Main(string[] args)
        {
            CleanOldLogs(14);
            int existingPort = FindRunningInstance(8000, 10);
            if (existingPort != -1)
            {
                OpenAppWindow("http://127.0.0.1:" + existingPort + "/");
                return;
            }

            int port = FindFreePort(8000, 50);
            string url = "http://127.0.0.1:" + port + "/";
            HttpListener listener = new HttpListener();
            listener.Prefixes.Add(url);
            listener.Start();

            Thread serverThread = new Thread(() =>
            {
                while (listener.IsListening)
                {
                    try
                    {
                        HttpListenerContext ctx = listener.GetContext();
                        ThreadPool.QueueUserWorkItem(_ => HandleRequest(ctx));
                    }
                    catch
                    {
                        break;
                    }
                }
            });
            serverThread.IsBackground = true;
            serverThread.Start();

            OpenAppWindow(url);
        }
    }
}
