pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs as QuickDialogs
import QtQuick.Layouts

import "../components"
import "../themes"

Item {
    id: root

    required property QtObject wishlistViewModel
    property string selectedCategory: "system:all"
    property string actionMessage: ""
    property string sortOrder: "newest"

    readonly property var categoryTabs: [
        {name: "All items", key: "system:all", color: Theme.primary}
    ]
        .concat(wishlistViewModel
            ? wishlistViewModel.categories.map(function(category) {
                const reservedName = ["all", "purchased", "all items"].includes(
                    category.name.toLowerCase()
                );
                return {
                    name: reservedName ? category.name + " (category)" : category.name,
                    key: "category:" + category.name,
                    color: category.color
                };
            })
            : [])
        .concat([{name: "Purchased", key: "system:purchased", color: Theme.textMuted}])

    function categoryKey(name) {
        return "category:" + name;
    }

    function itemById(itemId) {
        return wishlistViewModel.items.find(function(item) { return item.id === itemId; });
    }

    function compareNames(left, right) {
        return left.name.localeCompare(right.name, undefined, {sensitivity: "base"})
            || left.id.localeCompare(right.id);
    }

    function compareItems(left, right) {
        const recentOrder = right.createdAt - left.createdAt;
        const nameOrder = compareNames(left, right);
        if (sortOrder === "oldest")
            return -recentOrder || nameOrder;
        if (sortOrder === "name")
            return nameOrder || recentOrder;
        if (sortOrder === "priceAscending" || sortOrder === "priceDescending") {
            const currencyOrder = left.currency.localeCompare(right.currency);
            if (currencyOrder)
                return currencyOrder;
        }
        if (sortOrder === "priceAscending")
            return left.priceCents - right.priceCents || nameOrder;
        if (sortOrder === "priceDescending")
            return right.priceCents - left.priceCents || nameOrder;
        return recentOrder || nameOrder;
    }

    function changeItemStatus(item, status) {
        const previousCategory = selectedCategory;
        const previousScrollY = itemGrid.contentY;
        const wasPurchased = item.purchased;
        const originalCategory = item.category;
        const error = wishlistViewModel.setItemStatus(item.id, status);
        actionMessage = error;
        if (error.length)
            return;
        if (status === "purchased")
            selectedCategory = "system:purchased";
        else if (wasPurchased)
            selectedCategory = categoryKey(originalCategory);
        if (selectedCategory === previousCategory) {
            Qt.callLater(function() {
                itemGrid.contentY = previousScrollY;
            });
        }
    }

    component Field: TextField {
        implicitHeight: 40
        leftPadding: 10
        rightPadding: 10
        color: Theme.textPrimary
        placeholderTextColor: Theme.textMuted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontBody
        selectByMouse: true
        background: Rectangle {
            color: Theme.inputBackground
            radius: Theme.radiusSmall
            border.color: parent.activeFocus ? Theme.primary : Theme.border
        }
    }

    component ThemedScrollBar: ScrollBar {
        id: scrollBar

        contentItem: Rectangle {
            implicitWidth: 6
            implicitHeight: 6
            radius: width / 2
            color: scrollBar.pressed ? Theme.primary : Theme.textMuted
            opacity: scrollBar.active ? 1 : 0
        }
        background: Rectangle {
            color: "transparent"
        }
    }

    component Action: Button {
        id: button
        implicitHeight: 40
        leftPadding: 14
        rightPadding: 14
        contentItem: Text {
            text: button.text
            font: button.font
            color: button.enabled ? Theme.textPrimary : Theme.textMuted
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            color: button.enabled && button.hovered ? Theme.surfaceHover : Theme.inputBackground
            radius: Theme.radiusSmall
            border.color: button.visualFocus ? Theme.primary : Theme.border
        }
    }

    QuickDialogs.ColorDialog {
        id: categoryColorPicker
        title: "Choose category color"
        selectedColor: categoryColor.acceptableInput ? categoryColor.text : Theme.primary
        onAccepted: {
            const red = Math.round(selectedColor.r * 255).toString(16).padStart(2, "0");
            const green = Math.round(selectedColor.g * 255).toString(16).padStart(2, "0");
            const blue = Math.round(selectedColor.b * 255).toString(16).padStart(2, "0");
            categoryColor.text = ("#" + red + green + blue).toUpperCase();
        }
    }

    QuickDialogs.FileDialog {
        id: photoPicker
        title: "Choose a product photo"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.bmp)", "All files (*)"]
        onAccepted: itemDialog.setPhoto(selectedFile.toString())
    }

    Dialog {
        id: itemDialog
        objectName: "wishlistItemDialog"
        property string editingId: ""
        property string pendingCropPath: ""
        modal: true
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 32)
        padding: 20
        background: Rectangle {
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }

        function setPhoto(value) {
            if (pendingCropPath.length) {
                root.wishlistViewModel.discardCrop(pendingCropPath);
                pendingCropPath = "";
            }
            photoInput.text = value;
        }

        function openNew() {
            editingId = "";
            productLink.text = "";
            itemName.text = "";
            itemPrice.text = "";
            itemCurrency.text = "USD";
            setPhoto("");
            itemError.text = "";
            itemError.color = Theme.danger;
            categorySelect.currentIndex = root.wishlistViewModel.categories.findIndex(
                function(category) { return category.name === "Uncategorized"; }
            );
            open();
        }

        function openEdit(item) {
            editingId = item.id;
            productLink.text = item.productUrl;
            itemName.text = item.name;
            itemPrice.text = item.price;
            itemCurrency.text = item.currency;
            setPhoto(item.photoUrl);
            categorySelect.currentIndex = root.wishlistViewModel.categories.findIndex(
                function(category) { return category.name === item.category; }
            );
            itemError.text = "";
            itemError.color = Theme.danger;
            open();
        }

        function save() {
            const error = editingId.length
                ? root.wishlistViewModel.updateItem(
                    editingId, itemName.text, itemPrice.text, itemCurrency.text,
                    photoInput.text, productLink.text, categorySelect.currentText
                )
                : root.wishlistViewModel.saveItem(
                    itemName.text, itemPrice.text, itemCurrency.text,
                    photoInput.text, productLink.text, categorySelect.currentText
                );
            if (error.length) {
                itemError.color = Theme.danger;
                itemError.text = error;
            } else {
                close();
            }
        }

        onClosed: {
            if (pendingCropPath.length)
                root.wishlistViewModel.discardCrop(pendingCropPath);
            pendingCropPath = "";
        }

        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: itemDialog.editingId.length ? "Edit wishlist item" : "Save a wishlist item"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Label {
                text: "Paste a product link to fill in its details. Review or edit them before saving."
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Field {
                    id: productLink
                    objectName: "wishlistProductLink"
                    Layout.fillWidth: true
                    placeholderText: "Product link"
                    inputMethodHints: Qt.ImhUrlCharactersOnly
                }
                Action {
                    objectName: "wishlistFetchProduct"
                    text: "Fetch details"
                    onClicked: {
                        const result = root.wishlistViewModel.fetchProduct(productLink.text);
                        if (result.error) {
                            itemError.color = Theme.danger;
                            itemError.text = result.error;
                            return;
                        }
                        if (result.name.length) itemName.text = result.name;
                        if (result.price.length) itemPrice.text = result.price;
                        if (result.currency.length) itemCurrency.text = result.currency;
                        if (result.photoUrl.length) photoInput.text = result.photoUrl;
                        productLink.text = result.productUrl;
                        itemError.color = Theme.textSecondary;
                        itemError.text = "Details loaded where available. Review the fields before saving.";
                    }
                }
            }
            Field {
                id: itemName
                objectName: "wishlistItemName"
                Layout.fillWidth: true
                maximumLength: 200
                placeholderText: "Item name"
            }
            RowLayout {
                Layout.fillWidth: true
                Field {
                    id: itemPrice
                    objectName: "wishlistItemPrice"
                    Layout.fillWidth: true
                    placeholderText: "Price (e.g. 49.99)"
                    inputMethodHints: Qt.ImhFormattedNumbersOnly
                }
                Field {
                    id: itemCurrency
                    objectName: "wishlistItemCurrency"
                    Layout.preferredWidth: 90
                    maximumLength: 3
                    placeholderText: "USD"
                }
                ThemedComboBox {
                    id: categorySelect
                    objectName: "wishlistItemCategory"
                    Layout.fillWidth: true
                    model: root.wishlistViewModel.categories
                    textRole: "name"
                    displayText: currentIndex < 0 ? "Choose category" : currentText
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Field {
                    id: photoInput
                    objectName: "wishlistPhotoLink"
                    Layout.fillWidth: true
                    placeholderText: "Photo URL or choose a local image"
                    inputMethodHints: Qt.ImhUrlCharactersOnly
                }
                Action {
                    objectName: "wishlistChoosePhoto"
                    text: "Choose photo"
                    onClicked: photoPicker.open()
                }
                Action {
                    objectName: "wishlistCropPhoto"
                    visible: itemDialog.editingId.length > 0
                    text: "Crop"
                    onClicked: cropDialog.openFor(itemDialog.editingId, photoInput.text)
                }
            }
            Label {
                text: "The product link is saved with the item and opens when you select its card."
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                id: itemError
                objectName: "wishlistItemError"
                visible: text.length > 0
                color: Theme.danger
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Cancel"; onClicked: itemDialog.close() }
                PrimaryButton {
                    objectName: "wishlistSaveItem"
                    text: itemDialog.editingId.length ? "Save changes" : "Save item"
                    enabled: itemName.text.trim().length > 0 && itemPrice.text.length > 0
                        && photoInput.text.length > 0 && categorySelect.currentIndex >= 0
                    onClicked: {
                        itemDialog.save();
                    }
                }
            }
        }
    }

    Dialog {
        id: cropDialog
        objectName: "wishlistCropDialog"
        property string itemId: ""
        modal: true
        anchors.centerIn: parent
        width: Math.min(460, parent.width - 32)
        padding: 20
        background: Rectangle {
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }

        function openFor(id, source) {
            itemId = id;
            cropImage.source = source;
            cropError.text = "";
            cropZoom.value = 1;
            open();
            Qt.callLater(centerImage);
        }

        function centerImage() {
            if (cropImage.status !== Image.Ready || cropImage.width <= 0)
                return;
            cropImage.x = (cropViewport.width - cropImage.width) / 2;
            cropImage.y = (cropViewport.height - cropImage.height) / 2;
        }

        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: "Crop item photo"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Label {
                text: "Drag the photo to reposition it. Zoom in for a tighter square crop."
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Item {
                id: cropFrame
                Layout.alignment: Qt.AlignHCenter
                width: Math.min(340, cropDialog.width - 64)
                height: width
                Rectangle {
                    anchors.fill: parent
                    color: "transparent"
                    border.color: Theme.primary
                    border.width: 2
                }
                Item {
                    id: cropViewport
                    objectName: "wishlistCropViewport"
                    anchors.fill: parent
                    anchors.margins: 2
                    clip: true
                    Rectangle {
                        anchors.fill: parent
                        color: Theme.inputBackground
                    }
                    Image {
                        id: cropImage
                        asynchronous: true
                        cache: false
                        width: sourceSize.width > 0
                            ? sourceSize.width * Math.max(
                                cropViewport.width / sourceSize.width,
                                cropViewport.height / sourceSize.height
                            ) * cropZoom.value
                            : cropViewport.width
                        height: sourceSize.height > 0
                            ? sourceSize.height * Math.max(
                                cropViewport.width / sourceSize.width,
                                cropViewport.height / sourceSize.height
                            ) * cropZoom.value
                            : cropViewport.height
                        onStatusChanged: if (status === Image.Ready) Qt.callLater(cropDialog.centerImage)
                        onSourceSizeChanged: Qt.callLater(cropDialog.centerImage)
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: cropImage.status === Image.Ready
                        preventStealing: true
                        drag.target: cropImage
                        drag.axis: Drag.XAndYAxis
                        drag.minimumX: Math.min(0, cropViewport.width - cropImage.width)
                        drag.maximumX: 0
                        drag.minimumY: Math.min(0, cropViewport.height - cropImage.height)
                        drag.maximumY: 0
                        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: cropImage.status !== Image.Ready
                        text: cropImage.status === Image.Error
                            ? "Could not load this photo."
                            : "Loading photo..."
                        color: Theme.textSecondary
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Label { text: "Zoom"; color: Theme.textSecondary }
                Slider {
                    id: cropZoom
                    objectName: "wishlistCropZoom"
                    Layout.fillWidth: true
                    from: 1
                    to: 3
                    value: 1
                    background: Rectangle {
                        x: cropZoom.leftPadding
                        y: cropZoom.topPadding + cropZoom.availableHeight / 2 - height / 2
                        width: cropZoom.availableWidth
                        height: 4
                        radius: 2
                        color: Theme.border
                        Rectangle {
                            width: cropZoom.visualPosition * parent.width
                            height: parent.height
                            radius: parent.radius
                            color: Theme.primary
                        }
                    }
                    handle: Rectangle {
                        x: cropZoom.leftPadding + cropZoom.visualPosition
                            * (cropZoom.availableWidth - width)
                        y: cropZoom.topPadding + cropZoom.availableHeight / 2 - height / 2
                        width: 16
                        height: 16
                        radius: 8
                        color: cropZoom.pressed ? Theme.primaryHover : Theme.primary
                        border.color: Theme.textPrimary
                    }
                    onMoved: cropDialog.centerImage()
                }
            }
            Label {
                id: cropError
                objectName: "wishlistCropError"
                visible: text.length > 0
                color: Theme.danger
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Cancel"; onClicked: cropDialog.close() }
                PrimaryButton {
                    objectName: "wishlistApplyCrop"
                    text: "Use crop"
                    enabled: cropImage.status === Image.Ready
                    onClicked: {
                        const output = root.wishlistViewModel.cropOutputPath(cropDialog.itemId);
                        if (!output.length) {
                            cropError.text = "This item no longer exists.";
                            return;
                        }
                        cropViewport.grabToImage(function(result) {
                            if (!result.saveToFile(output)) {
                                cropError.text = "Could not create the cropped photo.";
                                return;
                            }
                            const error = root.wishlistViewModel.validateCrop(output);
                            if (error.length) {
                                root.wishlistViewModel.discardCrop(output);
                                cropError.text = error;
                                return;
                            }
                            itemDialog.setPhoto(root.wishlistViewModel.localFileUrl(output));
                            itemDialog.pendingCropPath = output;
                            cropDialog.close();
                        });
                    }
                }
            }
        }
    }

    Dialog {
        id: deleteDialog
        objectName: "wishlistDeleteDialog"
        property string itemId: ""
        modal: true
        anchors.centerIn: parent
        width: Math.min(420, parent.width - 32)
        padding: 20
        background: Rectangle {
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }
        function confirmDelete(item) {
            itemId = item.id;
            deletePrompt.text = "Delete \"" + item.name + "\" from your wishlist?";
            deleteError.text = "";
            open();
        }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                text: "Delete wishlist item?"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Label {
                id: deletePrompt
                objectName: "wishlistDeletePrompt"
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                id: deleteError
                objectName: "wishlistDeleteError"
                visible: text.length > 0
                color: Theme.danger
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Cancel"; onClicked: deleteDialog.close() }
                PrimaryButton {
                    objectName: "wishlistConfirmDelete"
                    text: "Delete"
                    onClicked: {
                        const error = root.wishlistViewModel.deleteItem(deleteDialog.itemId);
                        if (error.length)
                            deleteError.text = error;
                        else
                            deleteDialog.close();
                    }
                }
            }
        }
    }

    Dialog {
        id: categoryDialog
        objectName: "wishlistCategoryDialog"
        property string editingName: ""
        modal: true
        anchors.centerIn: parent
        width: Math.min(440, parent.width - 32)
        padding: 20
        background: Rectangle {
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }
        function openNew() {
            editingName = "";
            categoryName.text = "";
            categoryColor.text = Theme.primary.toString().toUpperCase();
            categoryError.text = "";
            open();
        }
        function openEdit(name, color) {
            editingName = name;
            categoryName.text = name;
            categoryColor.text = color;
            categoryError.text = "";
            open();
        }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: categoryDialog.editingName.length
                    ? "Edit wishlist category" : "New wishlist category"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Field {
                id: categoryName
                objectName: "wishlistCategoryName"
                Layout.fillWidth: true
                maximumLength: 100
                placeholderText: "Category name"
                enabled: categoryDialog.editingName !== "Uncategorized"
            }
            Label {
                visible: categoryDialog.editingName === "Uncategorized"
                text: "The Uncategorized category cannot be renamed, but its color can be changed."
                color: Theme.textSecondary
                font.pixelSize: Theme.fontSmall
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Field {
                    id: categoryColor
                    objectName: "wishlistCategoryColor"
                    Layout.fillWidth: true
                    maximumLength: 7
                    placeholderText: "#RRGGBB"
                    validator: RegularExpressionValidator { regularExpression: /#[0-9a-fA-F]{6}/ }
                }
                Rectangle {
                    width: 28
                    height: 28
                    radius: 14
                    color: categoryColor.acceptableInput ? categoryColor.text : "transparent"
                    border.color: Theme.border
                }
                Action { text: "Choose color"; onClicked: categoryColorPicker.open() }
            }
            Label {
                id: categoryError
                objectName: "wishlistCategoryError"
                visible: text.length > 0
                color: Theme.danger
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Cancel"; onClicked: categoryDialog.close() }
                PrimaryButton {
                    objectName: "wishlistSaveCategory"
                    text: categoryDialog.editingName.length ? "Save category" : "Create category"
                    enabled: categoryName.text.trim().length > 0 && categoryColor.acceptableInput
                    onClicked: {
                        const error = categoryDialog.editingName.length
                            ? root.wishlistViewModel.updateCategory(
                                categoryDialog.editingName, categoryName.text, categoryColor.text
                            )
                            : root.wishlistViewModel.saveCategory(
                                categoryName.text, categoryColor.text
                            );
                        if (error.length) {
                            categoryError.text = error;
                        } else {
                            if (root.selectedCategory === root.categoryKey(categoryDialog.editingName)
                                    || !categoryDialog.editingName.length)
                                root.selectedCategory = root.categoryKey(categoryName.text.trim());
                            categoryDialog.close();
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: categoryManager
        objectName: "wishlistCategoryManager"
        modal: true
        anchors.centerIn: parent
        width: Math.min(520, parent.width - 32)
        height: Math.min(520, parent.height - 32)
        padding: 20
        background: Rectangle {
            objectName: "wishlistCategoryManagerBackground"
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }
        contentItem: ColumnLayout {
            spacing: 10
            Label {
                text: "Manage wishlist categories"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Label {
                text: "Deleting a category moves its items to Uncategorized."
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            ListView {
                id: categoryRows
                objectName: "wishlistCategoryRows"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 6
                model: root.wishlistViewModel.categories
                ScrollBar.vertical: ThemedScrollBar {}
                delegate: Item {
                    id: categoryRow
                    required property string name
                    required property string color
                    width: ListView.view.width
                    height: 52
                    Rectangle {
                        objectName: "wishlistCategoryRowSurface"
                        anchors.fill: parent
                        radius: Theme.radiusSmall
                        color: Theme.inputBackground
                        border.color: Theme.border
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 8
                        spacing: 8
                        Rectangle {
                            width: 12
                            height: 12
                            radius: 6
                            color: categoryRow.color
                        }
                        Label {
                            text: categoryRow.name
                            textFormat: Text.PlainText
                            color: Theme.textPrimary
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                        Action {
                            objectName: "wishlistEditCategory" + categoryRow.name
                            text: "Edit"
                            onClicked: categoryDialog.openEdit(categoryRow.name, categoryRow.color)
                        }
                        Action {
                            objectName: "wishlistDeleteCategory" + categoryRow.name
                            visible: categoryRow.name !== "Uncategorized"
                            text: "Delete"
                            onClicked: {
                                categoryDeleteDialog.categoryName = categoryRow.name;
                                categoryDeletePrompt.text = "Delete \"" + categoryRow.name
                                    + "\"? Its items will move to Uncategorized.";
                                categoryDeleteError.text = "";
                                categoryManager.close();
                                Qt.callLater(categoryDeleteDialog.open);
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Close"; onClicked: categoryManager.close() }
                PrimaryButton {
                    objectName: "wishlistAddCategory"
                    text: "New category"
                    onClicked: categoryDialog.openNew()
                }
            }
        }
    }

    Dialog {
        id: categoryDeleteDialog
        objectName: "wishlistCategoryDeleteDialog"
        property string categoryName: ""
        modal: true
        anchors.centerIn: parent
        width: Math.min(420, parent.width - 32)
        padding: 20
        background: Rectangle {
            color: Theme.surface
            radius: Theme.radiusLarge
            border.color: Theme.border
        }
        Overlay.modal: Rectangle { color: "#99000000" }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                text: "Delete wishlist category?"
                color: Theme.textPrimary
                font.pixelSize: Theme.fontSubtitle
                font.bold: true
            }
            Label {
                id: categoryDeletePrompt
                objectName: "wishlistCategoryDeletePrompt"
                color: Theme.textSecondary
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Label {
                id: categoryDeleteError
                objectName: "wishlistCategoryDeleteError"
                visible: text.length > 0
                color: Theme.danger
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                Action { text: "Cancel"; onClicked: categoryDeleteDialog.close() }
                PrimaryButton {
                    objectName: "wishlistConfirmCategoryDelete"
                    text: "Delete"
                    onClicked: {
                        const error = root.wishlistViewModel.deleteCategory(
                            categoryDeleteDialog.categoryName
                        );
                        if (error.length) {
                            categoryDeleteError.text = error;
                        } else {
                            if (root.selectedCategory
                                    === root.categoryKey(categoryDeleteDialog.categoryName))
                                root.selectedCategory = "system:all";
                            categoryDeleteDialog.close();
                        }
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Theme.spacingPage
        spacing: 18

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                spacing: 2
                Label {
                    text: "Wishlist"
                    color: Theme.textPrimary
                    font.pixelSize: Theme.fontTitle
                    font.bold: true
                }
                Label {
                    text: "Keep track of things you would love to have."
                    color: Theme.textSecondary
                    font.pixelSize: Theme.fontBody
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }
            Action {
                objectName: "wishlistManageCategories"
                text: "Manage categories"
                Layout.preferredWidth: 160
                Layout.minimumWidth: 130
                onClicked: categoryManager.open()
            }
            PrimaryButton {
                objectName: "wishlistAddItem"
                text: "Add item"
                Layout.preferredWidth: 120
                Layout.minimumWidth: 100
                onClicked: itemDialog.openNew()
            }
            Label {
                objectName: "wishlistTotal"
                text: "Total: " + (root.wishlistViewModel.totals[root.selectedCategory] || "$0.00")
                color: Theme.textPrimary
                font.pixelSize: 24
                font.bold: true
                Layout.preferredWidth: 220
                Layout.minimumWidth: 140
                Layout.maximumWidth: 240
                Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                horizontalAlignment: Text.AlignRight
                wrapMode: Text.Wrap
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Flickable {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredHeight: 46
                contentWidth: categoryRow.implicitWidth
                contentHeight: height
                clip: true
                boundsBehavior: Flickable.StopAtBounds

                Row {
                    id: categoryRow
                    spacing: 8
                    Repeater {
                        model: root.categoryTabs
                        delegate: Button {
                            id: categoryButton
                            required property int index
                            required property string name
                            required property string key
                            required property string color
                            objectName: "wishlistCategoryTab" + categoryButton.index
                            checkable: true
                            checked: root.selectedCategory === categoryButton.key
                            onClicked: root.selectedCategory = categoryButton.key
                            contentItem: RowLayout {
                                spacing: 8
                                Rectangle {
                                    width: 10
                                    height: 10
                                    radius: 5
                                    color: categoryButton.color
                                }
                                Text {
                                    text: categoryButton.name
                                    color: Theme.textPrimary
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                            background: Rectangle {
                                color: categoryButton.checked ? Theme.surfaceHover : Theme.surface
                                radius: Theme.radiusMedium
                                border.color: categoryButton.checked ? categoryButton.color : Theme.border
                            }
                        }
                    }
                }
            }
            ThemedComboBox {
                objectName: "wishlistSortOrder"
                Layout.preferredWidth: 190
                Layout.minimumWidth: 150
                model: [
                    "Recently added",
                    "Oldest added",
                    "Name (A-Z)",
                    "Price low-high (by currency)",
                    "Price high-low (by currency)"
                ]
                currentIndex: 0
                onActivated: function(index) {
                    root.sortOrder = ["newest", "oldest", "name", "priceAscending", "priceDescending"][index];
                }
            }
        }

        RowLayout {
            visible: root.actionMessage.length > 0
            Layout.fillWidth: true
            Label {
                objectName: "wishlistActionError"
                visible: text.length > 0
                text: root.actionMessage
                color: Theme.danger
                wrapMode: Text.Wrap
            }
        }

        GridView {
            id: itemGrid
            objectName: "wishlistItemGrid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            clip: true
            cellWidth: 208
            cellHeight: 322
            model: root.wishlistViewModel
                ? root.wishlistViewModel.items.filter(function(item) {
                    return root.selectedCategory === "system:purchased"
                        ? item.purchased
                        : !item.purchased && (root.selectedCategory === "system:all"
                            || root.categoryKey(item.category) === root.selectedCategory);
                }).sort(function(left, right) {
                    return root.compareItems(left, right);
                })
                : []
            ScrollBar.vertical: ThemedScrollBar {}

            delegate: Item {
                id: cardContainer
                objectName: "wishlistCard" + cardContainer.itemId
                required property string itemId
                required property string name
                required property string productUrl
                required property string priceLabel
                required property string photoUrl
                required property string currency
                required property string category
                required property bool purchased
                required property bool preordered
                width: itemGrid.cellWidth - 14
                height: itemGrid.cellHeight - 8

                Rectangle {
                    anchors.fill: parent
                    color: cardContainer.purchased ? "#292B30" : Theme.surface
                    radius: Theme.radiusMedium
                    border.color: cardContainer.purchased ? Theme.textMuted : Theme.border
                    clip: true

                    ColumnLayout {
                        anchors.fill: parent
                        spacing: 0
                        Image {
                            Layout.fillWidth: true
                            Layout.preferredHeight: cardContainer.width
                            source: cardContainer.photoUrl
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            cache: true
                            sourceSize.width: 420
                            sourceSize.height: 420
                            Rectangle {
                                anchors.fill: parent
                                color: Theme.inputBackground
                                z: -1
                            }
                            Rectangle {
                                anchors.fill: parent
                                visible: cardContainer.purchased
                                color: "#777777"
                                opacity: 0.55
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.leftMargin: 8
                            Layout.rightMargin: 8
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 5
                                Rectangle {
                                    objectName: "wishlistPreorderIndicator"
                                    visible: cardContainer.preordered && !cardContainer.purchased
                                    width: 8
                                    height: 8
                                    radius: 4
                                    color: Theme.primary
                                }
                                Label {
                                    text: cardContainer.name
                                    textFormat: Text.PlainText
                                    color: cardContainer.purchased ? Theme.textMuted : Theme.textPrimary
                                    font.pixelSize: Theme.fontBody
                                    font.bold: true
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                }
                            }
                            Label {
                                text: cardContainer.priceLabel
                                textFormat: Text.PlainText
                                color: cardContainer.purchased ? Theme.textMuted : Theme.textSecondary
                                font.pixelSize: Theme.fontSmall
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                ThemedComboBox {
                                    objectName: "wishlistItemStatus" + cardContainer.itemId
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 30
                                    Layout.minimumWidth: 0
                                    implicitHeight: 30
                                    font.pixelSize: Theme.fontSmall
                                    model: ["Unpurchased", "Pre-ordered", "Purchased"]
                                    currentIndex: cardContainer.purchased
                                        ? 2 : cardContainer.preordered ? 1 : 0
                                    onActivated: function(index) {
                                        root.changeItemStatus(
                                        root.itemById(cardContainer.itemId),
                                        ["unpurchased", "preordered", "purchased"][index]
                                        );
                                    }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 4
                                Action {
                                    objectName: "wishlistEditItem" + cardContainer.itemId
                                    text: "Edit"
                                    Layout.preferredWidth: 85
                                    Layout.minimumWidth: 0
                                    implicitHeight: 26
                                    leftPadding: 4
                                    rightPadding: 4
                                    font.pixelSize: Theme.fontSmall
                                    onClicked: itemDialog.openEdit(root.itemById(cardContainer.itemId))
                                }
                                Action {
                                    objectName: "wishlistDeleteItem" + cardContainer.itemId
                                    text: "Delete"
                                    Layout.preferredWidth: 85
                                    Layout.minimumWidth: 0
                                    implicitHeight: 26
                                    leftPadding: 4
                                    rightPadding: 4
                                    font.pixelSize: Theme.fontSmall
                                    onClicked: deleteDialog.confirmDelete(root.itemById(cardContainer.itemId))
                                }
                            }
                        }
                    }
                    MouseArea {
                        width: cardContainer.width
                        height: cardContainer.width
                        cursorShape: Qt.PointingHandCursor
                        onClicked: Qt.openUrlExternally(cardContainer.productUrl)
                    }
                }
            }
        }

        Label {
            visible: itemGrid.count === 0
            text: root.selectedCategory === "system:all"
                ? "No wishlist items yet. Add an item to get started."
                : root.selectedCategory === "system:purchased"
        ? "No purchased items yet."
        : "This category is empty. Add an item to put something here."
            color: Theme.textSecondary
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
        }
    }
}