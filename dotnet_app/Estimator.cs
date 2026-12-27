using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace MapMyPic
{
    public class EstimateResult
    {
        public string path { get; set; }
        public string name { get; set; }
        public double lat { get; set; }
        public double lon { get; set; }
        public string address { get; set; }
        public string confidence { get; set; }
        public string reason { get; set; }
    }

    public static class Estimator
    {
        private static readonly HashSet<string> IgnoredFolders = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "output", "originals", "original", "backup", "backups", "raw",
            "인화용", "보정본", "백업", "정리", "원본", "수정본"
        };

        private class KnownPoint
        {
            public DateTime Dt;
            public double Lat;
            public double Lon;
            public string Name;
        }

        private class GeoPoint
        {
            public double Lat;
            public double Lon;
            public string Label;
        }

        private static DateTime? ParseExifDt(string value)
        {
            if (string.IsNullOrEmpty(value)) return null;
            DateTime dt;
            if (DateTime.TryParseExact(value.Trim(), "yyyy:MM:dd HH:mm:ss", CultureInfo.InvariantCulture, DateTimeStyles.None, out dt))
            {
                return dt;
            }
            return null;
        }

        public static string ExtractPlaceFromFolder(string folderName)
        {
            if (string.IsNullOrEmpty(folderName) || folderName.StartsWith(".")) return "";
            if (IgnoredFolders.Contains(folderName.Trim())) return "";
            string cleaned = Regex.Replace(folderName, @"^\d{4}[.\-_]?\d{2}(?:[.\-_]?\d{2})?[.\-_\s]*", "").Trim();
            cleaned = Regex.Replace(cleaned, @"[_\-]+", " ");
            cleaned = Regex.Replace(cleaned, @"\s+", " ").Trim();
            return cleaned;
        }

        private static GeoPoint GeocodeArcGis(string query)
        {
            if (string.IsNullOrEmpty(query)) return null;
            try
            {
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
                string url = "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&maxLocations=1&SingleLine=" + Uri.EscapeDataString(query);
                using (WebClient wc = new WebClient())
                {
                    wc.Encoding = Encoding.UTF8;
                    string json = wc.DownloadString(url);
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    Dictionary<string, object> dict = ser.Deserialize<Dictionary<string, object>>(json);
                    if (dict.ContainsKey("candidates"))
                    {
                        System.Collections.ArrayList arr = dict["candidates"] as System.Collections.ArrayList;
                        if (arr != null && arr.Count > 0)
                        {
                            Dictionary<string, object> c = arr[0] as Dictionary<string, object>;
                            double score = Convert.ToDouble(c["score"]);
                            if (score >= 80.0)
                            {
                                Dictionary<string, object> loc = c["location"] as Dictionary<string, object>;
                                return new GeoPoint
                                {
                                    Lat = Convert.ToDouble(loc["y"]),
                                    Lon = Convert.ToDouble(loc["x"]),
                                    Label = Convert.ToString(c["address"])
                                };
                            }
                        }
                    }
                }
            }
            catch { }
            return null;
        }

        private static string ReverseGeocodeKorean(double lat, double lon)
        {
            try
            {
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
                string nUrl = string.Format(
                    CultureInfo.InvariantCulture,
                    "https://nominatim.openstreetmap.org/reverse?lat={0}&lon={1}&format=jsonv2&accept-language=ko",
                    lat, lon
                );
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(nUrl);
                req.UserAgent = "MapMyPic/1.0";
                req.Timeout = 4000;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                {
                    string json = sr.ReadToEnd();
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    Dictionary<string, object> dict = ser.Deserialize<Dictionary<string, object>>(json);
                    if (dict != null && dict.ContainsKey("display_name"))
                    {
                        string name = Convert.ToString(dict["display_name"]).Trim();
                        if (!string.IsNullOrEmpty(name)) return name;
                    }
                }
            }
            catch { }
            return "";
        }

        public static List<EstimateResult> EstimatePhotos(List<PhotoItem> photos, List<string> targetPaths)
        {
            HashSet<string> targetSet = (targetPaths != null && targetPaths.Count > 0)
                ? new HashSet<string>(targetPaths, StringComparer.OrdinalIgnoreCase)
                : new HashSet<string>(photos.Where(p => !p.has_gps).Select(p => p.path), StringComparer.OrdinalIgnoreCase);

            Dictionary<string, List<KnownPoint>> knownByFolder = new Dictionary<string, List<KnownPoint>>(StringComparer.OrdinalIgnoreCase);
            foreach (PhotoItem p in photos)
            {
                if (p.has_gps && p.gps != null)
                {
                    DateTime? dt = ParseExifDt(p.taken_at);
                    if (dt.HasValue)
                    {
                        string folder = Path.GetDirectoryName(p.path) ?? "";
                        if (!knownByFolder.ContainsKey(folder)) knownByFolder[folder] = new List<KnownPoint>();
                        knownByFolder[folder].Add(new KnownPoint { Dt = dt.Value, Lat = p.gps.lat, Lon = p.gps.lon, Name = p.name });
                    }
                }
            }
            foreach (List<KnownPoint> list in knownByFolder.Values)
            {
                list.Sort((a, b) => a.Dt.CompareTo(b.Dt));
            }

            Dictionary<string, GeoPoint> folderGeoCache = new Dictionary<string, GeoPoint>(StringComparer.OrdinalIgnoreCase);
            Dictionary<string, string> revGeoCache = new Dictionary<string, string>();
            List<EstimateResult> results = new List<EstimateResult>();

            Func<double, double, string> getAddr = delegate(double lat, double lon)
            {
                string key = string.Format(CultureInfo.InvariantCulture, "{0:F3},{1:F3}", lat, lon);
                if (!revGeoCache.ContainsKey(key))
                {
                    revGeoCache[key] = ReverseGeocodeKorean(lat, lon);
                }
                return revGeoCache[key];
            };

            foreach (PhotoItem p in photos)
            {
                if (!targetSet.Contains(p.path)) continue;
                string folder = Path.GetDirectoryName(p.path) ?? "";
                DateTime? dt = ParseExifDt(p.taken_at);
                List<KnownPoint> known = knownByFolder.ContainsKey(folder) ? knownByFolder[folder] : null;

                if (dt.HasValue && known != null && known.Count > 0)
                {
                    KnownPoint before = known.LastOrDefault(k => k.Dt <= dt.Value);
                    KnownPoint after = known.FirstOrDefault(k => k.Dt >= dt.Value);
                    if (before != null && after != null && before.Dt != after.Dt)
                    {
                        double totalSec = (after.Dt - before.Dt).TotalSeconds;
                        if (totalSec <= 3600.0)
                        {
                            double ratio = (dt.Value - before.Dt).TotalSeconds / totalSec;
                            double lat = before.Lat + (after.Lat - before.Lat) * ratio;
                            double lon = before.Lon + (after.Lon - before.Lon) * ratio;
                            results.Add(new EstimateResult
                            {
                                path = p.path,
                                name = p.name,
                                lat = Math.Round(lat, 6),
                                lon = Math.Round(lon, 6),
                                address = getAddr(lat, lon),
                                confidence = "high",
                                reason = string.Format("시간 보간 ({0} ~ {1})", before.Name, after.Name)
                            });
                            continue;
                        }
                    }

                    KnownPoint nearest = null;
                    double minDiff = double.MaxValue;
                    foreach (KnownPoint k in new KnownPoint[] { before, after })
                    {
                        if (k == null) continue;
                        double diff = Math.Abs((dt.Value - k.Dt).TotalSeconds);
                        if (diff < minDiff) { minDiff = diff; nearest = k; }
                    }
                    if (nearest != null && minDiff <= 7200.0)
                    {
                        string conf = minDiff <= 1800.0 ? "medium" : "low";
                        string prefix = minDiff <= 1800.0 ? "인접 시간" : "유사 시간";
                        results.Add(new EstimateResult
                        {
                            path = p.path,
                            name = p.name,
                            lat = Math.Round(nearest.Lat, 6),
                            lon = Math.Round(nearest.Lon, 6),
                            address = getAddr(nearest.Lat, nearest.Lon),
                            confidence = conf,
                            reason = string.Format("{0}({1}분 차이): {2}", prefix, (int)(minDiff / 60), nearest.Name)
                        });
                        continue;
                    }
                }

                string place = ExtractPlaceFromFolder(Path.GetFileName(folder));
                if (string.IsNullOrEmpty(place))
                {
                    string parent = Path.GetDirectoryName(folder);
                    if (!string.IsNullOrEmpty(parent))
                    {
                        place = ExtractPlaceFromFolder(Path.GetFileName(parent));
                    }
                }
                if (!string.IsNullOrEmpty(place))
                {
                    if (!folderGeoCache.ContainsKey(place))
                    {
                        folderGeoCache[place] = GeocodeArcGis(place);
                    }
                    GeoPoint geo = folderGeoCache[place];
                    if (geo != null)
                    {
                        string addr = getAddr(geo.Lat, geo.Lon);
                        results.Add(new EstimateResult
                        {
                            path = p.path,
                            name = p.name,
                            lat = Math.Round(geo.Lat, 6),
                            lon = Math.Round(geo.Lon, 6),
                            address = string.IsNullOrEmpty(addr) ? geo.Label : addr,
                            confidence = "medium",
                            reason = "폴더명 추정: " + place
                        });
                    }
                }
            }

            return results;
        }
    }
}
