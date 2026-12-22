"""Stop oversized private uploads while Django is parsing multipart content."""
from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload


class PrivateFileLimitHandler(FileUploadHandler):
    def __init__(self, request=None):
        super().__init__(request)
        self.private = bool(request and request.path.startswith('/api/pipecloud/platform/files/'))
        self.received = 0
        self.files = 0

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.files += 1
        if self.private and self.files > 1:
            self.request.private_upload_error = '一次只能上传一个文件'
            raise StopUpload(connection_reset=True)

    def receive_data_chunk(self, raw_data, start):
        self.received += len(raw_data)
        if self.private and self.received > settings.ERP_MAX_FILE_SIZE:
            self.request.private_upload_error = '文件超过大小限制'
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None
