#import <Cocoa/Cocoa.h>
#import <CFNetwork/CFNetwork.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <vector>
#include "whisper.h"

static NSString *origin = @"http://127.0.0.1:8767";
static NSString *resource(NSString *name) {
    return [NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:name];
}

static NSDictionary *decode(NSData *data, bool preview) {
    static whisper_context *models[2] = {};
    auto &ctx = models[preview];
    if (!ctx) {
        auto options = whisper_context_default_params();
        options.use_gpu = false;
        NSString *model = preview ? @"ggml-base.en.bin" : @"ggml-small.en.bin";
        ctx = whisper_init_from_file_with_params(resource(model).fileSystemRepresentation, options);
        if (!ctx) return nil;
    }
    auto pcm = (const int16_t *)data.bytes;
    std::vector<float> samples(data.length/2);
    int peak = 0;
    for (size_t i=0;i<samples.size();++i) {
        samples[i] = pcm[i]/32768.f;
        peak = std::max(peak, abs((int)pcm[i]));
    }
    if (peak < 32) return @{@"raw":@"", @"clean":@""};
    auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.language = "en";
    p.no_context = p.no_timestamps = p.suppress_nst = true;
    p.print_progress = p.print_timestamps = false;
    p.single_segment = preview;
    p.n_threads = 4;
    if (preview) {
        p.greedy.best_of = 1;
        p.temperature_inc = 0;
        p.audio_ctx = 320 + (samples.size()+319)/320;
    }
    if (whisper_full(ctx,p,samples.data(),(int)samples.size())) return nil;
    NSMutableString *text = [NSMutableString string];
    for(int i=0;i<whisper_full_n_segments(ctx);i++)
        [text appendString:[NSString stringWithUTF8String:whisper_full_get_segment_text(ctx,i)] ?: @""];
    NSMutableString *clean = [text mutableCopy];
    for (NSArray *rule in @[@[@"(?i)(?<![\\w’'-])u+(?:m+|h+)(?![\\w’'-]),?",@""],
                           @[@" +([.,!?;:])",@"$1"], @[@"[,;:]+(?=[.?!])",@""],
                           @[@" {2,}",@" "], @[@"^[\\s.,!?;:]+",@""]])
        [clean replaceOccurrencesOfString:rule[0] withString:rule[1] options:NSRegularExpressionSearch range:NSMakeRange(0,clean.length)];
    return @{@"raw":text,@"clean":clean};
}

static void reply(int fd,int status,id result) {
    bool html = [result isKindOfClass:NSData.class];
    NSData *body = html ? result : [NSJSONSerialization dataWithJSONObject:result options:0 error:nil];
    NSString *header = [NSString stringWithFormat:@"HTTP/1.1 %d %@\r\nConnection: close\r\nCache-Control: no-store\r\nX-Frame-Options: DENY\r\nContent-Type: %@; charset=utf-8\r\nContent-Length: %lu\r\n\r\n", status,status==200?@"OK":@"Error",html?@"text/html":@"application/json",body.length];
    for (NSData *part in @[[header dataUsingEncoding:NSUTF8StringEncoding],body]) {
        for (size_t pos=0;pos<part.length;) {
            ssize_t n = write(fd,(const char *)part.bytes+pos,part.length-pos);
            if(n<=0) return;
            pos+=n;
        }
    }
}

static void handle(int fd) {
    timeval timeout = {8,0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    CFHTTPMessageRef req = CFHTTPMessageCreateEmpty(NULL,true);
    id owner = CFBridgingRelease(req);
    __attribute__((objc_precise_lifetime)) id keep = owner;
    UInt8 buf[16384];
    size_t total=0;
    while(!CFHTTPMessageIsHeaderComplete(req)){
        ssize_t n=read(fd,buf,sizeof(buf));
        if(n<=0 || (total+=n)>32768 || !CFHTTPMessageAppendBytes(req,buf,n)) return;
    }
    auto header = [&](NSString *key)->NSString *{
        return CFBridgingRelease(CFHTTPMessageCopyHeaderFieldValue(req,(__bridge CFStringRef)key));
    };
    NSString *method=CFBridgingRelease(CFHTTPMessageCopyRequestMethod(req));
    NSURL *url=CFBridgingRelease(CFHTTPMessageCopyRequestURL(req));
    if(![header(@"Host") isEqual:@"127.0.0.1:8767"]) return reply(fd,403,@{});
    if([method isEqual:@"GET"]){
        if([@[@"/", @"/Liquidify.html", @"/index.html"] containsObject:url.path]) return reply(fd,200,[NSData dataWithContentsOfFile:resource(@"Liquidify.html")]);
        if([url.path isEqual:@"/health"]) return reply(fd,200,@{@"liquidify":@YES,@"dictation":@YES,@"pcm":@YES});
        return reply(fd,404,@{});
    }
    bool preview=[url.path isEqual:@"/preview"];
    if(![method isEqual:@"POST"] || ![header(@"Origin") isEqual:origin] ||
       ![header(@"Content-Type") isEqual:@"audio/pcm"] ||
       (!preview && ![url.path isEqual:@"/transcribe"])) return reply(fd,403,@{});
    NSInteger len=header(@"Content-Length").integerValue;
    if(len<=0 || len%2 || len>32000*(preview?16:305)) return reply(fd,400,@{});
    NSMutableData *data=[NSMutableData dataWithData:CFBridgingRelease(CFHTTPMessageCopyBody(req))];
    while(data.length<len){
        ssize_t n=read(fd,buf,MIN(sizeof(buf),len-data.length));
        if(n<=0)return;
        [data appendBytes:buf length:n];
    }
    if(data.length!=len)return;
    static dispatch_queue_t queue=dispatch_queue_create("Liquidify.voice",DISPATCH_QUEUE_SERIAL);
    __block NSDictionary *result;
    dispatch_sync(queue,^{result=decode(data,preview);});
    reply(fd,result?200:500,result?:@{@"error":@"Could not transcribe audio."});
}

static void openChrome(){
    NSURL *chrome=[NSWorkspace.sharedWorkspace URLForApplicationWithBundleIdentifier:@"com.google.Chrome"];
    if(chrome) [NSWorkspace.sharedWorkspace openURLs:@[[NSURL URLWithString:origin]] withApplicationAtURL:chrome configuration:NSWorkspaceOpenConfiguration.configuration completionHandler:nil];
    else {
        NSAlert *alert=[NSAlert new];
        alert.messageText=@"Google Chrome is required to open Liquidify.";
        [alert runModal];
        [NSApp terminate:nil];
    }
}

@interface App : NSObject<NSApplicationDelegate>
@end
@implementation App
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)visible {
    openChrome(); return YES;
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {openChrome();}
@end

int main(int argc,char **argv) {
    @autoreleasepool {
        signal(SIGPIPE,SIG_IGN);
        int sock=socket(AF_INET,SOCK_STREAM,0), yes=1;
        setsockopt(sock,SOL_SOCKET,SO_REUSEADDR,&yes,sizeof(yes));
        sockaddr_in address={};
        address.sin_family=AF_INET;
        address.sin_port=htons(8767);
        address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        bool test=argc==2 && !strcmp(argv[1],"--test");
        if(bind(sock,(sockaddr *)&address,sizeof(address)) || listen(sock,16)){
            if(!test){
                NSAlert *alert=[NSAlert new];
                alert.messageText=@"Port 8767 is in use. Quit the other Liquidify server and reopen the app.";
                [alert runModal];
            }
            return 1;
        }
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            dispatch_semaphore_t slots=dispatch_semaphore_create(12);
            while(true){
                int fd=accept(sock,NULL,NULL);
                if(fd<0)break;
                if(dispatch_semaphore_wait(slots,DISPATCH_TIME_NOW)){close(fd);continue;}
                dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
                    @autoreleasepool {handle(fd);}
                    close(fd);
                    dispatch_semaphore_signal(slots);
                });
            }
        });
        if(test)dispatch_main();
        NSApplication *application=NSApplication.sharedApplication;
        __attribute__((objc_precise_lifetime)) App *delegate=[App new];
        application.delegate=delegate;
        NSMenu *menu=[NSMenu new];
        NSMenuItem *item=[menu addItemWithTitle:@"Liquidify" action:nil keyEquivalent:@""];
        item.submenu=[NSMenu new];
        [item.submenu addItemWithTitle:@"Quit Liquidify" action:@selector(terminate:) keyEquivalent:@"q"];
        application.mainMenu=menu;
        [application run];
    }
}
