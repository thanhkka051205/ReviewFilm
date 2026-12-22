package vn.reviewstudio.remote;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.util.Base64;
import android.webkit.*;
import android.widget.*;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;

/** LAN-only remote controller. No Python, FFmpeg, local models or JS/native bridge in APK. */
public class MainActivity extends Activity {
    private WebView web;
    private EditText address;
    private String origin="", authorization="";
    private ValueCallback<Uri[]> chooser;
    private static final int PICK=731;
    private boolean privateIPv4(String h) {
        if(h==null||!h.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))return false;
        String[] n=h.split("\\.");int a=Integer.parseInt(n[0]),b=Integer.parseInt(n[1]);
        for(String x:n)if(Integer.parseInt(x)>255)return false;
        return a==10 || a==192&&b==168 || a==172&&b>=16&&b<=31;
    }
    private String getOrigin(Uri u){
        return u.getScheme()+"://"+u.getHost()+":"+(u.getPort()==-1?80:u.getPort());
    }
    private boolean same(Uri u){return "http".equals(u.getScheme())&&privateIPv4(u.getHost())&&origin.equals(getOrigin(u))&&u.getUserInfo()==null;}
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        LinearLayout bar=new LinearLayout(this);bar.setPadding(8,8,8,8);
        address=new EditText(this);address.setSingleLine(true);address.setHint("192.168.1.10:7860");address.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
        bar.addView(address,new LinearLayout.LayoutParams(0,-2,1));Button go=new Button(this);go.setText("Kết nối");bar.addView(go);root.addView(bar);
        web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);
        WebSettings settings=web.getSettings();settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);settings.setAllowFileAccess(false);settings.setAllowContentAccess(true);settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){return !same(req.getUrl());}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                if(!same(req.getUrl()))return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",null,new ByteArrayInputStream(new byte[0]));return null;
            }
            @Override public void onReceivedHttpAuthRequest(WebView view,HttpAuthHandler handler,String host,String realm){
                if(!privateIPv4(host)||!host.equals(Uri.parse(origin).getHost())){handler.cancel();return;}
                runOnUiThread(()->{
                    LinearLayout fields=new LinearLayout(MainActivity.this);fields.setOrientation(LinearLayout.VERTICAL);fields.setPadding(36,0,36,0);
                    EditText user=new EditText(MainActivity.this);user.setHint("Tài khoản trên PC");user.setText("studio");fields.addView(user);
                    EditText pass=new EditText(MainActivity.this);pass.setHint("Mật khẩu trên PC");pass.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);fields.addView(pass);
                    new AlertDialog.Builder(MainActivity.this).setTitle("Đăng nhập Review Studio").setView(fields).setNegativeButton("Hủy",(d,w)->handler.cancel()).setOnCancelListener(d->handler.cancel()).setPositiveButton("Đăng nhập",(d,w)->{
                        String u=user.getText().toString(),p=pass.getText().toString();authorization="Basic "+Base64.encodeToString((u+":"+p).getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP);handler.proceed(u,p);
                    }).show();
                });
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> cb,FileChooserParams params){
                if(chooser!=null)chooser.onReceiveValue(null);chooser=cb;
                try{Intent intent=params.createIntent();if(params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE)intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);startActivityForResult(intent,PICK);return true;}catch(Exception e){chooser.onReceiveValue(null);chooser=null;return false;}
            }
        });
        web.setDownloadListener((url,agent,disposition,mime,length)->{
            Uri u=Uri.parse(url);if(!same(u)){Toast.makeText(this,"Đã chặn liên kết ngoài PC",Toast.LENGTH_LONG).show();return;}
            try{DownloadManager.Request req=new DownloadManager.Request(u);req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                if(!authorization.isEmpty())req.addRequestHeader("Authorization",authorization);
                if(mime!=null&&!mime.isEmpty())req.setMimeType(mime);
                String name=URLUtil.guessFileName(url,disposition,mime).replaceAll("[^\\p{L}\\p{N}._ -]","_");
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS,System.currentTimeMillis()+"_"+name);
                ((DownloadManager)getSystemService(DOWNLOAD_SERVICE)).enqueue(req);Toast.makeText(this,"Đã gửi yêu cầu tải",Toast.LENGTH_SHORT).show();
            }catch(Exception ex){Toast.makeText(this,"Không tải được tệp; hãy tải từ trình duyệt PC",Toast.LENGTH_LONG).show();}
        });
        go.setOnClickListener(v->{
            String raw=address.getText().toString().trim();if(!raw.startsWith("http://"))raw="http://"+raw;
            Uri u=Uri.parse(raw);int port=u.getPort()==-1?80:u.getPort();
            if(!"http".equals(u.getScheme())||!privateIPv4(u.getHost())||u.getUserInfo()!=null||port<1||port>65535){Toast.makeText(this,"Nhập IP Wi-Fi riêng của PC và cổng",Toast.LENGTH_LONG).show();return;}
            final String next=getOrigin(u);
            new AlertDialog.Builder(this).setTitle("Kết nối Wi-Fi riêng").setMessage("HTTP nội bộ không mã hóa. Chỉ dùng Wi-Fi riêng tin cậy; không mở cổng ra Internet. Máy PC phải đang chạy Review Studio LAN.").setNegativeButton("Hủy",null).setPositiveButton("Kết nối",(d,w)->{authorization="";web.clearCache(true);origin=next;web.loadUrl(origin+"/");}).show();
        });
    }
    @Override protected void onActivityResult(int code,int result,Intent data){super.onActivityResult(code,result,data);if(code==PICK&&chooser!=null){chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result,data));chooser=null;}}
    @Override public void onBackPressed(){if(web.canGoBack())web.goBack();else super.onBackPressed();}
    @Override protected void onDestroy(){authorization="";if(chooser!=null)chooser.onReceiveValue(null);web.destroy();super.onDestroy();}
}
