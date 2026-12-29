#import <Foundation/Foundation.h>
#import <ImageCaptureCore/ImageCaptureCore.h>
@interface Reader : NSObject<ICDeviceBrowserDelegate,ICCameraDeviceDelegate>
@property(strong) ICDeviceBrowser *browser;
@property(strong) NSProgress *progress;
@property(strong) NSString *target;
@property int status;
@end
@implementation Reader
-(void)deviceBrowser:(ICDeviceBrowser*)b didAddDevice:(ICDevice*)d moreComing:(BOOL)c {
 if(![d isKindOfClass:[ICCameraDevice class]] || (d.usbVendorID!=9842 && ![d.name containsString:@"HERO11"])) return;
 NSLog(@"Camera %@",d.name); d.delegate=self; [d requestOpenSession];
}
-(void)deviceBrowser:(ICDeviceBrowser*)b didRemoveDevice:(ICDevice*)d moreGoing:(BOOL)c{}
-(void)didRemoveDevice:(ICDevice*)d {exit(4);}
-(void)device:(ICDevice*)d didOpenSessionWithError:(NSError*)e {NSLog(@"open %@", e?:@"OK"); if(e)exit(3);}
-(void)device:(ICDevice*)d didCloseSessionWithError:(NSError*)e {exit(self.status);}
-(void)cameraDeviceDidRemoveAccessRestriction:(ICDevice*)d{}
-(void)cameraDeviceDidEnableAccessRestriction:(ICDevice*)d{}
-(void)cameraDevice:(ICCameraDevice*)d didAddItems:(NSArray*)a{}
-(void)cameraDevice:(ICCameraDevice*)d didRemoveItems:(NSArray*)a{}
-(void)cameraDevice:(ICCameraDevice*)d didRenameItems:(NSArray*)a{}
-(void)cameraDeviceDidChangeCapability:(ICCameraDevice*)d{}
-(void)cameraDevice:(ICCameraDevice*)d didReceivePTPEvent:(NSData*)data{}
-(void)cameraDevice:(ICCameraDevice*)d didReceiveThumbnail:(CGImageRef)t forItem:(ICCameraItem*)i error:(NSError*)e{}
-(void)cameraDevice:(ICCameraDevice*)d didReceiveMetadata:(NSDictionary*)m forItem:(ICCameraItem*)i error:(NSError*)e{}
-(BOOL)cameraDevice:(ICCameraDevice*)d shouldGetThumbnailOfItem:(ICCameraItem*)i{return NO;}
-(BOOL)cameraDevice:(ICCameraDevice*)d shouldGetMetadataOfItem:(ICCameraItem*)i{return NO;}
-(void)deviceDidBecomeReadyWithCompleteContentCatalog:(ICCameraDevice*)d {
 NSLog(@"catalog %lu",(unsigned long)d.mediaFiles.count);
 NSMutableArray *matches=[NSMutableArray new];
 for(ICCameraFile *f in d.mediaFiles){
 NSString *n=f.name.uppercaseString;
 if(![n hasSuffix:@".MP4"]) continue;
 NSLog(@"%@ %lld bytes duration %.1f",n,f.fileSize,f.duration);
 if([n isEqual:self.target]) [matches addObject:f];
 }
 if(!self.target){[d requestCloseSession];return;}
 if(matches.count!=1){
   NSLog(@"Expected one matching MP4, got %lu",(unsigned long)matches.count);
   self.status=2;
   [d requestCloseSession];return;
 }
 ICCameraFile *f=matches[0];
 NSURL *dir=[NSURL fileURLWithPath:[[NSFileManager defaultManager] currentDirectoryPath] isDirectory:YES];
 if([[NSFileManager defaultManager] fileExistsAtPath:[dir URLByAppendingPathComponent:f.name].path]){
   NSLog(@"Destination already exists.");self.status=6;[d requestCloseSession];return;
 }
 NSLog(@"Copying %@ to %@",f.name,dir);
 self.progress=[f requestDownloadWithOptions:@{ICDownloadsDirectoryURL:dir,ICDeleteAfterSuccessfulDownload:@NO,ICOverwrite:@NO,ICDownloadSidecarFiles:@NO} completion:^(NSString*name,NSError*err){NSLog(@"import %@ %@",name,err?:@"OK");if(err)exit(5);[d requestCloseSession];}];
}
@end
int main(int argc,char**argv){@autoreleasepool{
 Reader*r=[Reader new];if(argc>1)r.target=[@(argv[1]) uppercaseString];r.browser=[ICDeviceBrowser new];r.browser.delegate=r;[r.browser start];
 for(int i=0;i<1800;i++){[[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:1]];if(i==18&&!r.browser.devices.count){NSLog(@"No camera");return 1;}if(i%20==10&&r.progress)NSLog(@"%.1f%%",100*r.progress.fractionCompleted);}
}return 1;}
