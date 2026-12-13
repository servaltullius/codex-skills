using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

namespace NexusApi
{
    public static class CredentialStore
    {
        private const uint Generic = 1;
        private const uint LocalMachine = 2;
        private const int NotFound = 1168;

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct Credential
        {
            internal uint Flags;
            internal uint Type;
            internal string TargetName;
            internal string Comment;
            internal FILETIME LastWritten;
            internal uint BlobSize;
            internal IntPtr Blob;
            internal uint Persist;
            internal uint AttributeCount;
            internal IntPtr Attributes;
            internal string TargetAlias;
            internal string UserName;
        }

        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CredReadW(string target, uint type, uint flags, out IntPtr credential);

        [DllImport("advapi32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CredWriteW(ref Credential credential, uint flags);

        [DllImport("advapi32.dll", ExactSpelling = true)]
        private static extern void CredFree(IntPtr credential);

        public static byte[] Read(string target)
        {
            if (!CredReadW(target, Generic, 0, out IntPtr pointer))
            {
                int error = Marshal.GetLastWin32Error();
                if (error == NotFound)
                    return null;
                throw new Win32Exception(error);
            }

            try
            {
                Credential credential = Marshal.PtrToStructure<Credential>(pointer);
                byte[] blob = new byte[credential.BlobSize];
                if (blob.Length > 0)
                    Marshal.Copy(credential.Blob, blob, 0, blob.Length);
                return blob;
            }
            finally
            {
                CredFree(pointer);
            }
        }

        public static void Write(string target, byte[] blob)
        {
            GCHandle buffer = GCHandle.Alloc(blob, GCHandleType.Pinned);
            try
            {
                var credential = new Credential
                {
                    Type = Generic,
                    TargetName = target,
                    BlobSize = (uint)blob.Length,
                    Blob = buffer.AddrOfPinnedObject(),
                    Persist = LocalMachine,
                    UserName = "apikey"
                };
                if (!CredWriteW(ref credential, 0))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
            }
            finally
            {
                buffer.Free();
            }
        }
    }
}
