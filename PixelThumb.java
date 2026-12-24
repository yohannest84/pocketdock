import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.media.MediaMetadataRetriever;
import android.media.MediaDataSource;
import android.graphics.ImageDecoder;
import java.io.*;
import java.util.Base64;

// Invoked as a temporary shell process, never installed as a phone app.
public final class PixelThumb {
    static Bitmap make(File file, boolean movie) throws Exception {
        if (movie) {
            MediaMetadataRetriever r=new MediaMetadataRetriever();
            try {
                r.setDataSource(new MediaDataSource() {
                    final RandomAccessFile f=new RandomAccessFile(file,"r");
                    public synchronized int readAt(long pos,byte[] buf,int off,int size) throws IOException {
                        f.seek(pos); return f.read(buf,off,size);
                    }
                    public long getSize() throws IOException {return f.length();}
                    public void close() throws IOException {f.close();}
                });
                return r.getScaledFrameAtTime(0,MediaMetadataRetriever.OPTION_CLOSEST_SYNC,360,270);
            } finally { r.release(); }
        }
        return ImageDecoder.decodeBitmap(ImageDecoder.createSource(file),(decoder,info,source)->{
            int w=info.getSize().getWidth(),h=info.getSize().getHeight();
            float scale=Math.min(1f,360f/Math.max(w,h));
            decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            decoder.setTargetSize(Math.max(1,Math.round(w*scale)),Math.max(1,Math.round(h*scale)));
        });
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in=new BufferedReader(new InputStreamReader(System.in,"UTF-8"));
        DataOutputStream out=new DataOutputStream(new BufferedOutputStream(System.out));
        String line;
        while ((line=in.readLine())!=null) {
            byte[] bytes=null;
            try {
                String path=new String(Base64.getDecoder().decode(line.substring(1)),"UTF-8");
                File f=new File(path);
                if (!path.startsWith("/storage/emulated/0/") || path.contains("/../") || !f.isFile()) throw new IOException();
                Bitmap b=make(f,line.startsWith("V"));
                if (b!=null) {
                    ByteArrayOutputStream buffer=new ByteArrayOutputStream();
                    b.compress(Bitmap.CompressFormat.JPEG,80,buffer);
                    b.recycle();
                    bytes=buffer.toByteArray();
                }
            } catch (Throwable ignored) {System.err.println(ignored.getClass().toString());for(StackTraceElement e:ignored.getStackTrace())System.err.println(e.toString());}
            out.writeInt(bytes==null ? 0 : bytes.length);
            if(bytes!=null) out.write(bytes);
            out.flush();
        }
    }
}
