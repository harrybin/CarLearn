using System;
using System.Globalization;
using System.Reflection;

namespace LearnOnTheRoad.NetFx
{
    // ICLRRuntimeHost::ExecuteInDefaultAppDomain can only call "static int Method(string)".
    // This forwards such a call to pythonnet's "static int Method(IntPtr data, int size)" loader entry points,
    // replacing clr-loader's ClrLoader.dll, which is published for x86 and x64 only.
    public static class Bridge
    {
        public static int Invoke(string request)
        {
            string[] parts = request.Split('|');
            if (parts.Length != 5)
            {
                return -2;
            }
            MethodInfo method = Assembly.LoadFrom(parts[0]).GetType(parts[1], true).GetMethod(
                parts[2],
                BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static,
                null,
                new[] { typeof(IntPtr), typeof(int) },
                null);
            if (method == null)
            {
                return -3;
            }
            IntPtr data = new IntPtr(long.Parse(parts[3], CultureInfo.InvariantCulture));
            int size = int.Parse(parts[4], CultureInfo.InvariantCulture);
            return (int)method.Invoke(null, new object[] { data, size });
        }
    }
}
