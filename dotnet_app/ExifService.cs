using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.Serialization;
using System.Text;
using System.Threading.Tasks;

namespace MapMyPic
{
    public class GpsInfo
    {
        public double lat { get; set; }
        public double lon { get; set; }
        public string source { get; set; }
        public string confidence { get; set; }
    }

    public class PhotoItem
    {
        public string name { get; set; }
        public string path { get; set; }
        public bool has_gps { get; set; }
        public GpsInfo gps { get; set; }
        public string taken_at { get; set; }
    }

    public static class ExifService
    {
        private const int TagGpsLatRef = 0x0001;
        private const int TagGpsLat = 0x0002;
        private const int TagGpsLonRef = 0x0003;
        private const int TagGpsLon = 0x0004;
        private const int TagGpsProcessingMethod = 0x001B;
        private const int TagDateTimeOriginal = 0x9003;

        private static readonly HashSet<string> SupportedExtensions = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            ".jpg", ".jpeg"
        };

        private static byte[] ToDmsBytes(double value)
        {
            double absVal = Math.Abs(value);
            uint degrees = (uint)Math.Floor(absVal);
            double minFloat = (absVal - degrees) * 60.0;
            uint minutes = (uint)Math.Floor(minFloat);
            uint seconds = (uint)Math.Round((minFloat - minutes) * 60.0 * 100.0);

            byte[] buf = new byte[24];
            Buffer.BlockCopy(BitConverter.GetBytes(degrees), 0, buf, 0, 4);
            Buffer.BlockCopy(BitConverter.GetBytes((uint)1), 0, buf, 4, 4);
            Buffer.BlockCopy(BitConverter.GetBytes(minutes), 0, buf, 8, 4);
            Buffer.BlockCopy(BitConverter.GetBytes((uint)1), 0, buf, 12, 4);
            Buffer.BlockCopy(BitConverter.GetBytes(seconds), 0, buf, 16, 4);
            Buffer.BlockCopy(BitConverter.GetBytes((uint)100), 0, buf, 20, 4);
            return buf;
        }

        private static double DmsBytesToDecimal(byte[] data, string refStr)
        {
            if (data == null || data.Length < 24) return 0.0;
            uint degN = BitConverter.ToUInt32(data, 0);
            uint degD = BitConverter.ToUInt32(data, 4);
            uint minN = BitConverter.ToUInt32(data, 8);
            uint minD = BitConverter.ToUInt32(data, 12);
            uint secN = BitConverter.ToUInt32(data, 16);
            uint secD = BitConverter.ToUInt32(data, 20);
            double deg = degD != 0 ? (double)degN / degD : 0.0;
            double min = minD != 0 ? (double)minN / minD : 0.0;
            double sec = secD != 0 ? (double)secN / secD : 0.0;
            double dec = deg + min / 60.0 + sec / 3600.0;
            if (refStr == "S" || refStr == "W") dec = -dec;
            return dec;
        }

        private static PropertyItem CreatePropItem(int id, short type, byte[] value, Image template)
        {
            PropertyItem item = template.PropertyItems.Length > 0
                ? template.PropertyItems[0]
                : (PropertyItem)FormatterServices.GetUninitializedObject(typeof(PropertyItem));
            item.Id = id;
            item.Type = type;
            item.Len = value.Length;
            item.Value = value;
            return item;
        }

        public static GpsInfo ReadGpsInfo(string imagePath)
        {
            try
            {
                using (FileStream fs = new FileStream(imagePath, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (Image img = Image.FromStream(fs, false, false))
                {
                    if (!img.PropertyIdList.Contains(TagGpsLat) || !img.PropertyIdList.Contains(TagGpsLon) ||
                        !img.PropertyIdList.Contains(TagGpsLatRef) || !img.PropertyIdList.Contains(TagGpsLonRef))
                    {
                        return null;
                    }

                    string latRef = Encoding.ASCII.GetString(img.GetPropertyItem(TagGpsLatRef).Value).Trim('\0');
                    string lonRef = Encoding.ASCII.GetString(img.GetPropertyItem(TagGpsLonRef).Value).Trim('\0');
                    double lat = DmsBytesToDecimal(img.GetPropertyItem(TagGpsLat).Value, latRef);
                    double lon = DmsBytesToDecimal(img.GetPropertyItem(TagGpsLon).Value, lonRef);

                    string source = "original";
                    string confidence = null;
                    if (img.PropertyIdList.Contains(TagGpsProcessingMethod))
                    {
                        byte[] rawMethod = img.GetPropertyItem(TagGpsProcessingMethod).Value;
                        string method = Encoding.ASCII.GetString(rawMethod).Replace("\0", "").Trim();
                        if (method.Contains("MapMyPic-Est:"))
                        {
                            source = "estimated";
                            string conf = method.Substring(method.IndexOf("MapMyPic-Est:", StringComparison.Ordinal) + 13).Trim(' ', '\r', '\n').ToLowerInvariant();
                            confidence = (conf == "high" || conf == "medium" || conf == "low") ? conf : "medium";
                        }
                        else if (method.Contains("MapMyPic:"))
                        {
                            source = "mapmypic";
                            string conf = method.Substring(method.IndexOf("MapMyPic:", StringComparison.Ordinal) + 9).Trim(' ', '\r', '\n').ToLowerInvariant();
                            confidence = (conf == "high" || conf == "medium" || conf == "low") ? conf : null;
                        }
                        else if (method.Contains("MapMyPic"))
                        {
                            source = "mapmypic";
                        }
                    }

                    return new GpsInfo { lat = lat, lon = lon, source = source, confidence = confidence };
                }
            }
            catch
            {
                return null;
            }
        }

        public static string ReadTakenAt(string imagePath)
        {
            try
            {
                using (FileStream fs = new FileStream(imagePath, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (Image img = Image.FromStream(fs, false, false))
                {
                    if (!img.PropertyIdList.Contains(TagDateTimeOriginal)) return null;
                    string raw = Encoding.ASCII.GetString(img.GetPropertyItem(TagDateTimeOriginal).Value).Trim('\0', ' ');
                    return string.IsNullOrEmpty(raw) ? null : raw;
                }
            }
            catch
            {
                return null;
            }
        }

        public static void WriteGpsInfo(string imagePath, double lat, double lon, string outputPath, string source, string confidence)
        {
            string outDir = Path.GetDirectoryName(outputPath);
            if (!string.IsNullOrEmpty(outDir) && !Directory.Exists(outDir))
            {
                Directory.CreateDirectory(outDir);
            }

            string tempPath = outputPath + ".tmp";
            using (FileStream fs = new FileStream(imagePath, FileMode.Open, FileAccess.Read, FileShare.Read))
            using (Image img = Image.FromStream(fs, false, false))
            {
                string latRef = lat >= 0 ? "N\0" : "S\0";
                string lonRef = lon >= 0 ? "E\0" : "W\0";
                img.SetPropertyItem(CreatePropItem(TagGpsLatRef, 2, Encoding.ASCII.GetBytes(latRef), img));
                img.SetPropertyItem(CreatePropItem(TagGpsLat, 5, ToDmsBytes(lat), img));
                img.SetPropertyItem(CreatePropItem(TagGpsLonRef, 2, Encoding.ASCII.GetBytes(lonRef), img));
                img.SetPropertyItem(CreatePropItem(TagGpsLon, 5, ToDmsBytes(lon), img));

                string methodText;
                if (source == "estimated")
                {
                    string c = (confidence == "high" || confidence == "medium" || confidence == "low") ? confidence : "medium";
                    methodText = "ASCII\0\0\0MapMyPic-Est:" + c;
                }
                else
                {
                    if (confidence == "high" || confidence == "medium" || confidence == "low")
                        methodText = "ASCII\0\0\0MapMyPic:" + confidence;
                    else
                        methodText = "ASCII\0\0\0MapMyPic";
                }
                img.SetPropertyItem(CreatePropItem(TagGpsProcessingMethod, 7, Encoding.ASCII.GetBytes(methodText), img));

                ImageCodecInfo jpegCodec = ImageCodecInfo.GetImageEncoders().First(enc => enc.FormatID == ImageFormat.Jpeg.Guid);
                EncoderParameters encParams = new EncoderParameters(1);
                encParams.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 95L);
                img.Save(tempPath, jpegCodec, encParams);
            }

            if (File.Exists(outputPath)) File.Delete(outputPath);
            File.Move(tempPath, outputPath);
        }

        public static void ClearGpsInfo(string imagePath, string outputPath)
        {
            string outDir = Path.GetDirectoryName(outputPath);
            if (!string.IsNullOrEmpty(outDir) && !Directory.Exists(outDir))
            {
                Directory.CreateDirectory(outDir);
            }

            string tempPath = outputPath + ".tmp";
            using (FileStream fs = new FileStream(imagePath, FileMode.Open, FileAccess.Read, FileShare.Read))
            using (Image img = Image.FromStream(fs, false, false))
            {
                int[] gpsTags = new int[] { TagGpsLatRef, TagGpsLat, TagGpsLonRef, TagGpsLon, TagGpsProcessingMethod };
                foreach (int tag in gpsTags)
                {
                    if (img.PropertyIdList.Contains(tag))
                    {
                        img.RemovePropertyItem(tag);
                    }
                }
                ImageCodecInfo jpegCodec = ImageCodecInfo.GetImageEncoders().First(enc => enc.FormatID == ImageFormat.Jpeg.Guid);
                EncoderParameters encParams = new EncoderParameters(1);
                encParams.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 95L);
                img.Save(tempPath, jpegCodec, encParams);
            }

            if (File.Exists(outputPath)) File.Delete(outputPath);
            File.Move(tempPath, outputPath);
        }

        public static PhotoItem ReadPhotoItem(string imagePath)
        {
            GpsInfo gps = null;
            string takenAt = null;
            try
            {
                using (FileStream fs = new FileStream(imagePath, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (Image img = Image.FromStream(fs, false, false))
                {
                    int[] ids = img.PropertyIdList;
                    if (ids.Contains(TagGpsLat) && ids.Contains(TagGpsLon) &&
                        ids.Contains(TagGpsLatRef) && ids.Contains(TagGpsLonRef))
                    {
                        string latRef = Encoding.ASCII.GetString(img.GetPropertyItem(TagGpsLatRef).Value).Trim('\0');
                        string lonRef = Encoding.ASCII.GetString(img.GetPropertyItem(TagGpsLonRef).Value).Trim('\0');
                        double lat = DmsBytesToDecimal(img.GetPropertyItem(TagGpsLat).Value, latRef);
                        double lon = DmsBytesToDecimal(img.GetPropertyItem(TagGpsLon).Value, lonRef);

                        string source = "original";
                        string confidence = null;
                        if (ids.Contains(TagGpsProcessingMethod))
                        {
                            byte[] rawMethod = img.GetPropertyItem(TagGpsProcessingMethod).Value;
                            string method = Encoding.ASCII.GetString(rawMethod).Replace("\0", "").Trim();
                            if (method.Contains("MapMyPic-Est:"))
                            {
                                source = "estimated";
                                string conf = method.Substring(method.IndexOf("MapMyPic-Est:", StringComparison.Ordinal) + 13).Trim(' ', '\r', '\n').ToLowerInvariant();
                                confidence = (conf == "high" || conf == "medium" || conf == "low") ? conf : "medium";
                            }
                            else if (method.Contains("MapMyPic:"))
                            {
                                source = "mapmypic";
                                string conf = method.Substring(method.IndexOf("MapMyPic:", StringComparison.Ordinal) + 9).Trim(' ', '\r', '\n').ToLowerInvariant();
                                confidence = (conf == "high" || conf == "medium" || conf == "low") ? conf : null;
                            }
                            else if (method.Contains("MapMyPic"))
                            {
                                source = "mapmypic";
                            }
                        }

                        gps = new GpsInfo { lat = lat, lon = lon, source = source, confidence = confidence };
                    }

                    if (ids.Contains(TagDateTimeOriginal))
                    {
                        string raw = Encoding.ASCII.GetString(img.GetPropertyItem(TagDateTimeOriginal).Value).Trim('\0', ' ');
                        if (!string.IsNullOrEmpty(raw)) takenAt = raw;
                    }
                }
            }
            catch { }

            return new PhotoItem
            {
                name = Path.GetFileName(imagePath),
                path = imagePath,
                has_gps = gps != null,
                gps = gps,
                taken_at = takenAt
            };
        }

        public static List<PhotoItem> ScanFolder(string folderPath, bool recursive)
        {
            SearchOption opt = recursive ? SearchOption.AllDirectories : SearchOption.TopDirectoryOnly;
            string[] files = Directory.EnumerateFiles(folderPath, "*.*", opt)
                .Where(f => SupportedExtensions.Contains(Path.GetExtension(f)))
                .OrderBy(f => f, StringComparer.OrdinalIgnoreCase)
                .ToArray();

            PhotoItem[] items = new PhotoItem[files.Length];
            Parallel.For(0, files.Length, i =>
            {
                items[i] = ReadPhotoItem(files[i]);
            });
            return new List<PhotoItem>(items);
        }
    }
}
