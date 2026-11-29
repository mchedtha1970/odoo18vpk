import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { imageUrl } from "@web/core/utils/urls";
import { isBinarySize } from "@web/core/utils/binary";
import { ImageField, imageField } from "@web/views/fields/image/image_field";

export class VpkPhotoViewerField extends ImageField {
    static template = "vpk_maintenance.PhotoViewerField";

    setup() {
        super.setup();
        this.fileViewer = useFileViewer();
    }

    get fullImageUrl() {
        const { record, name } = this.props;
        const value = record.data[name];
        if (isBinarySize(value) && record.resId) {
            return imageUrl(record.resModel, record.resId, name, { unique: this.rawCacheKey });
        }
        return this.getUrl(name);
    }

    onImageClick() {
        const { record, name } = this.props;
        if (!record.data[name] || !this.state.isValid) {
            return;
        }
        const url = this.fullImageUrl;
        const file = {
            id: `${record.resModel}_${record.resId || record.id}`,
            displayName: record.data.name || _t("รูปภาพสิ่งที่จะซ่อม"),
            name: record.data.name || "image",
            mimetype: "image/png",
            isImage: true,
            isViewable: true,
            defaultSource: url,
            downloadUrl: record.resId
                ? `/web/content/${record.resModel}/${record.resId}/${name}?download=true`
                : url,
        };
        this.fileViewer.open(file);
    }
}

registry.category("fields").add("vpk_photo_viewer", {
    ...imageField,
    component: VpkPhotoViewerField,
});
