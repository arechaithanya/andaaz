#import <Foundation/Foundation.h>
#import <Vision/Vision.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        for (int i = 1; i < argc; i++) {
            @autoreleasepool {
                NSString *path = [NSString stringWithUTF8String:argv[i]];
                VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
                request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
                request.recognitionLanguages = @[@"en-US"];
                VNImageRequestHandler *handler = [[VNImageRequestHandler alloc]
                    initWithURL:[NSURL fileURLWithPath:path] options:@{}];
                NSError *error = nil;
                if (![handler performRequests:@[request] error:&error]) {
                    fprintf(stderr, "Vision OCR failed (%ld)\n", (long)error.code);
                    continue;
                }
                NSMutableArray *lines = [NSMutableArray array];
                for (VNRecognizedTextObservation *observation in request.results) {
                    if (CGRectGetMidY(observation.boundingBox) >= .45) continue;
                    NSString *line = [observation topCandidates:1].firstObject.string;
                    if (line) [lines addObject:line];
                }
                NSData *data = [NSJSONSerialization dataWithJSONObject:@{
                    @"path": path, @"text": [lines componentsJoinedByString:@" "]
                } options:0 error:nil];
                if (data) printf("%s\n", [[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] UTF8String]);
            }
        }
    }
    return 0;
}
